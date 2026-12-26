"""Apply the adoption rules on development, then once on the reserved occupations."""

import argparse
import json
from time import perf_counter

import numpy as np
import torch
from safetensors.torch import load_file
from torch.nn import functional as F

from ml.representations import digest
from ml.sk10 import data as old
from ml.sk10.model import restore as restore_sk10
from ml.sk10.train import ndcg, without
from ml.sk11.data import DOC, HAVE, KNOW, WANT, WORK, Sampler, load, partition, probes
from ml.sk11.model import restore
from ml.sk11.train import ARMS, SEEDS, predict

K = 8
TAIL = 1.25 / 2  # Fourth evaluation of this family: 98.75% intervals.
RELATED = ("five", "five_context", "two", "two_context")
ROLE_TASKS = ("prepared", "aspiring")


class Existing:
    """CC-SK10 as deployed and three methods without training, on identical queries."""

    def __init__(self, panel, semantic):
        previous = old.load()
        lock = json.loads((old.DOC / "lock.json").read_bytes())
        path = old.WORK / "model.safetensors"
        assert digest(path.read_bytes()) == lock["checkpoint"]
        self.model = restore_sk10(load_file(path))
        assert previous.codes == panel.codes
        place = {n["uid"]: i for i, n in enumerate(previous.nodes)}
        self.place = torch.tensor([place.get(n["uid"], -1) for n in panel.nodes])
        j, _, i = panel.triples.T
        self.observed = torch.zeros(len(panel.nodes), len(panel.codes))
        self.observed[i, j] = 1
        self.idf = 1 + torch.log((len(panel.codes) + 1) / (self.observed.sum(1) + 1))
        self.vectors = semantic
        self.roots = F.normalize(self.observed.T @ semantic)

    def translate(self, ids):
        return torch.where(ids >= 0, self.place[ids.clamp_min(0)], -1)

    def sk10(self, held, studied, wanted):
        context = torch.cat([studied, wanted], 1)
        return self.model(self.translate(held), self.translate(context))

    def scores(self, held, studied, wanted):
        every = torch.cat([held, studied, wanted], 1)
        valid, at = (every >= 0).float(), every.clamp_min(0)

        def pooled(table, weight):
            return torch.einsum("bl,bld->bd", weight, table[at]) / weight.sum(1, keepdim=True)

        return {
            "CC-SK10": self.sk10(held, studied, wanted),
            "Direct overlap": pooled(self.observed, valid),
            "Rarity overlap": pooled(self.observed, valid * self.idf[at]),
            "MiniLM": F.normalize(pooled(self.vectors, valid)) @ self.roots.T,
        }


def batches(method, student):
    parts = [method(*p) for p in zip(*(x.split(64) for x in student), strict=True)]
    return {k: torch.cat([p[k] for p in parts]) for k in parts[0]}


class Measure:
    def __init__(self, panel):
        j, _, i = panel.triples.T
        self.observed = torch.zeros(len(panel.nodes), len(panel.codes))
        self.observed[i, j] = 1
        self.links = self.observed.sum(0)
        self.family = torch.tensor([int(c[:2]) for c in panel.codes])

    def __call__(self, scores, student, y, grades):
        hidden = without(scores, y)
        order = hidden.argsort(dim=1, descending=True, stable=True)
        top = order[:, :K]
        full = scores.argsort(dim=1, descending=True, stable=True)[:, :K]
        relevant = grades > 0
        hits = relevant.gather(1, order).float()
        first = torch.where(hits.any(1), 1 / (hits.argmax(1) + 1.0), 0)
        every = torch.cat(student, 1)
        seen = self.observed[every.clamp_min(0)] * (every >= 0)[..., None]
        exposure = torch.bincount(full.flatten(), minlength=scores.size(1)).double()
        rows = {f"ndcg{k}": ndcg(hidden, grades, k) for k in (5, 8, 10)}
        rows |= dict(
            precision=hits[:, :K].mean(1),
            recall=hits[:, :K].sum(1) / relevant.sum(1).clamp_min(1),
            mrr=first,
            own=(full == y[:, None]).any(1).float(),
            matched=(seen.sum(1).gather(1, full) > 0).float().mean(1),
            family=(self.family[top] == self.family[y][:, None]).float().mean(1),
        )
        overall = dict(
            coverage=int((exposure > 0).sum()),
            links=float(np.corrcoef(self.links.numpy(), exposure.numpy())[0, 1]),
        )
        return {k: v.double().numpy() for k, v in rows.items()}, overall


def by_origin(values, y, origins):
    """Average repeated draws first, so the occupation stays the unit of uncertainty."""
    y = y.numpy()
    return np.array([values[y == j].mean() if (y == j).any() else np.nan for j in origins])


def interval(delta, seed=1111):
    delta = delta[~np.isnan(delta)]
    draws = np.random.default_rng(seed).integers(len(delta), size=(10000, len(delta)))
    low, high = np.percentile(delta[draws].mean(1), [TAIL, 100 - TAIL])
    return [float(delta.mean()), float(low), float(high)]


def roles(model, existing, panel, origins):
    """One study area, first as something known, then as something wanted."""
    sampler = Sampler(panel, 780)
    rows = []
    for j in origins:
        area = sampler.pick(sampler.rows[j]["Knowledge"], 1)
        if area:
            rows.append((sampler.skills(j, 3), area))
    held = old.pad([r[0] for r in rows], HAVE)
    area = old.pad([r[1] for r in rows], KNOW)
    none = torch.full((len(rows), KNOW), -1)
    wide = torch.full((len(rows), WANT - KNOW), -1)
    known = held, area, torch.cat([none, wide], 1)
    wanted = held, none, torch.cat([area, wide], 1)

    def changed(score):
        a, b = (
            score(*s).argsort(dim=1, descending=True, stable=True)[:, :K] for s in (known, wanted)
        )
        return float(1 - (a[:, :, None] == b[:, None]).any(2).float().mean())

    return {"CC-SK11": changed(model), "CC-SK10": changed(existing.sk10)}


def branches(model, tasks):
    """How alike the two branch scores are, and how far each spreads them."""
    result = {}
    for name, (student, _, _) in tasks.items():
        trace = {}
        model(*(x[:128] for x in student), trace=trace)
        a, b = (trace[k] - trace[k].mean(1, keepdim=True) for k in ("gcn", "gmf"))
        evidence = trace["features"] @ trace["weights"]
        same = trace["gcn"].topk(K).indices[:, :, None] == trace["gmf"].topk(K).indices[:, None]
        result[name] = dict(
            correlation=float(((a * b).sum(1) / (a.norm(dim=1) * b.norm(dim=1))).mean()),
            shared_top8=float(same.any(2).float().mean()),
            spread={
                "gcn": float(a.std(1).mean()),
                "gmf": float(b.std(1).mean()),
                "evidence": float(evidence.std(1).mean()),
            },
        )
    return result


def latency(fn, student):
    fn(*(x[:1] for x in student))
    times = []
    for i in range(200):
        start = perf_counter()
        fn(*(x[i : i + 1] for x in student))
        times.append(1000 * (perf_counter() - start))
    return [float(v) for v in np.percentile(times, [50, 95])]


@torch.no_grad()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="Score the reserved occupations")
    group = "test" if parser.parse_args().open else "development"
    target = DOC / ("results.json" if group == "test" else "readiness.json")
    assert not target.exists(), f"{target.name} was already written."
    torch.set_num_threads(4)
    lock = json.loads((DOC / "lock.json").read_bytes())
    assert digest((DOC / "protocol.md").read_bytes()) == lock["protocol"]
    if group == "test":
        ready = json.loads((DOC / "readiness.json").read_bytes())
        assert ready["checkpoint"] == lock["checkpoint"] and all(ready["gates"].values())
    panel = load()
    origins = sorted(partition(len(panel.codes))[group])
    from backend.app.services.embeddings import encode, local_encoder

    semantic = torch.tensor(encode(local_encoder(), [n["name"] for n in panel.nodes]))
    existing = Existing(panel, semantic)
    measure = Measure(panel)
    models = {}
    for r in lock["runs"]:
        assert digest((WORK / r["file"]).read_bytes()) == r["sha256"]
        models[f"{r['arm']}-{r['seed']}"] = restore(load_file(WORK / r["file"]), r["arm"])
    chosen = lock["selected"].split(".")[0]
    tasks = probes(panel, origins, 778 if group == "test" else 777, allowed=existing.place >= 0)
    # The application ranks only with at least one skill. See amendment.md.
    for name, (student, y, label) in tasks.items():
        usable = (student[0] >= 0).any(1)
        tasks[name] = tuple(x[usable] for x in student), y[usable], label
    external = None
    if group == "test":  # Development must not see the independent labels.
        from ml.sk11.programmes import relevance

        external, siblings = relevance(panel.codes)
    table, overall, primary, check = {}, {}, {}, {}
    for task, (student, y, label) in tasks.items():
        outputs = batches(existing.scores, student)
        outputs |= {name: predict(m, student) for name, m in models.items()}
        for name, scores in outputs.items():
            assert scores.isfinite().all()
            rows, whole = measure(scores, student, y, panel.grades[label][y])
            table.setdefault(name, {})[task] = {k: float(v.mean()) for k, v in rows.items()}
            overall.setdefault(name, {})[task] = whole
            primary.setdefault(name, {})[task] = by_origin(rows["ndcg8"], y, origins)
            if external is not None:
                apart = scores.masked_fill(siblings[y], -torch.inf)
                value = ndcg(apart, external[y]).double().numpy()
                value[~(external[y] > 0).any(1).numpy()] = np.nan
                check.setdefault(name, {})[task] = by_origin(value, y, origins)

    def average(source, names, chosen_tasks=tuple(tasks)):
        # An occupation without labels for a task is averaged over the tasks it has.
        rows = np.ma.masked_invalid([source[n][t] for n in names for t in chosen_tasks])
        return rows.mean(0).filled(np.nan)

    def arm(name):
        return [f"{name}-{s}" for s in SEEDS]

    def compare(source, chosen_tasks=tuple(tasks)):
        joint = average(source, arm("joint"), chosen_tasks)
        return {a: interval(joint - average(source, arm(a), chosen_tasks)) for a in ARMS[1:]}

    ours, theirs = average(primary, [chosen]), average(primary, ["CC-SK10"])
    gain = ours - theirs
    families = np.array([panel.codes[j][:2] for j in origins])
    per_family = {
        f: [int((families == f).sum()), float(gain[families == f].mean())]
        for f in sorted(set(families))
    }
    by_task = {t: interval(primary[chosen][t] - primary["CC-SK10"][t]) for t in tasks}

    def both(task, key, source=table):
        return source[chosen][task][key], source["CC-SK10"][task][key]

    speed = latency(models[chosen], tasks["five_context"][0])
    whole = interval(gain)
    gates = {
        "primary": whole[0] >= 0.01 and whole[1] > 0,
        "related_tasks": all(by_task[t][1] >= -0.01 for t in RELATED),
        "own_occupation": all(both(t, "own")[0] >= both(t, "own")[1] - 0.08 for t in tasks),
        "matched": all(both(t, "matched")[0] >= 0.95 for t in ("five", "five_context")),
        "coverage": all(
            both(t, "coverage", overall)[0] >= 0.9 * both(t, "coverage", overall)[1] for t in tasks
        ),
        "links": all(
            both(t, "links", overall)[0] <= both(t, "links", overall)[1] + 0.05 for t in tasks
        ),
        "families": all(v[1] >= -0.05 for v in per_family.values() if v[0] >= 8),
        "latency": speed[1] < 100,
    }
    record = dict(
        group=group,
        origins=len(origins),
        checkpoint=lock["checkpoint"],
        selected=chosen,
        primary={n: float(np.nanmean(average(primary, [n]))) for n in primary},
        gain=whole,
        gain_by_task=by_task,
        components=compare(primary),
        components_on_role_tasks=compare(primary, ROLE_TASKS),
        role_change=roles(models[chosen], existing, panel, origins),
        branches=branches(models[chosen], tasks),
        families=per_family,
        latency_ms=speed,
        tasks=table,
        overall=overall,
    )
    if external is not None:
        lift = interval(average(check, [chosen]) - average(check, ["CC-SK10"]))
        gates["programmes"] = lift[0] > 0 and lift[1] >= -0.005
        record["programmes"] = dict(
            occupations=int((~np.isnan(average(check, [chosen]))).sum()),
            ndcg={n: float(np.nanmean(average(check, [n]))) for n in check},
            gain=lift,
            gain_by_task={t: interval(check[chosen][t] - check["CC-SK10"][t]) for t in tasks},
            components=compare(check),
        )
    record |= dict(gates=gates, adopted=group == "test" and all(gates.values()))
    target.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
    for name in ["CC-SK10", "Direct overlap", "Rarity overlap", "MiniLM", chosen]:
        print(f"{name:<16}", {t: round(table[name][t]["ndcg8"], 4) for t in tasks})
    print("primary gain", whole, "\ncomponents", record["components"], "\ngates", gates)


if __name__ == "__main__":
    main()
