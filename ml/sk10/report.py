"""Apply the adoption rules on development, then once on the reserved occupations."""

import argparse
import json
from time import perf_counter

import numpy as np
import torch
from safetensors.torch import load_file
from torch.nn import functional as F

from backend.app.services.context_graph import DOC as SK4_DOC
from ml.representations import digest
from ml.sk3.model import restore as restore_sk3
from ml.sk3.model import standardize
from ml.sk10.data import CONTEXT, DOC, LENGTH, WORK, Sampler, general, load, pad, partition, probes
from ml.sk10.model import restore
from ml.sk10.train import ndcg, predict, without

K = 8
# Third evaluation of this design family, so the 5% error rate is split three ways.
TAIL = 2.5 / 3


def deployed():
    root = WORK.parent / "cc-sk3"
    lock = json.loads((DOC.parent / "sk3/lock.json").read_bytes())
    path = root / "joint.safetensors"
    assert digest(path.read_bytes()) == lock["checkpoint"]
    assert json.loads((SK4_DOC / "lock.json").read_bytes())["selected"] == 8
    return restore_sk3(load_file(path))


class Existing:
    """Previous methods on identical inputs. SK4 context uses its published role weights."""

    def __init__(self, panel, semantic):
        self.model = deployed()
        self.panel = panel
        jobs = len(panel.codes)
        j, _, i = panel.triples.T
        self.observed = torch.zeros(len(panel.nodes), jobs)
        self.observed[i, j] = 1
        self.weight = torch.zeros_like(self.observed)
        self.weight[i, j] = panel.strength
        self.idf = 1 + torch.log((jobs + 1) / (self.observed.sum(1) + 1))
        self.vectors = semantic
        self.roots = F.normalize(self.observed.T @ semantic)

    def context(self, c):
        rows = []
        for ids in c.tolist():
            total, mass = torch.zeros(len(self.panel.codes)), 0
            for role, table, weight in ((2, self.weight, 1), (3, self.observed, 2)):
                keys = [i for i in ids if i >= 0 and self.panel.kind[i] == role]
                if keys:
                    total += weight * table[keys].mean(0)
                    mass += weight
            rows.append(total / max(mass, 1))
        return 8 * torch.stack(rows)

    def scores(self, x, c):
        trace = {}
        sk3 = self.model(x, trace)
        extra = self.context(c)
        every = torch.cat([x, c], 1)
        valid = (every >= 0).float()
        at = every.clamp_min(0)

        def pooled(table, weight):
            return torch.einsum("bl,bld->bd", weight, table[at]) / weight.sum(1, keepdim=True)

        return {
            "CC-SK4": sk3 + extra,
            "CC-SK3": sk3,
            "SK4 joint + context": standardize(trace["neural"]) + extra,
            "SK4 GCN + context": standardize(trace["graph_score"]) + extra,
            "SK4 GMF + context": standardize(trace["gmf_score"]) + extra,
            "Direct overlap": pooled(self.observed, valid),
            "Rarity overlap": pooled(self.observed, valid * self.idf[at]),
            "MiniLM": F.normalize(pooled(self.vectors, valid)) @ self.roots.T,
        }


def batches(method, x, c):
    parts = [method(a, b) for a, b in zip(x.split(64), c.split(64), strict=True)]
    return {k: torch.cat([p[k] for p in parts]) for k in parts[0]}


class Measure:
    def __init__(self, panel):
        self.panel = panel
        j, _, i = panel.triples.T
        self.observed = torch.zeros(len(panel.nodes), len(panel.codes))
        self.observed[i, j] = 1
        self.degree = self.observed.sum(0)
        self.family = torch.tensor([int(c[:2]) for c in panel.codes])

    def __call__(self, scores, x, c, y):
        top = without(scores, y).argsort(dim=1, descending=True, stable=True)[:, :K]
        full = scores.argsort(dim=1, descending=True, stable=True)[:, :K]
        every = torch.cat([x, c], 1)
        hits = self.observed[every.clamp_min(0)] * (every >= 0)[..., None]
        skill = self.observed[x.clamp_min(0)] * (x >= 0)[..., None]
        share = skill.sum(1) / (x >= 0).sum(1, keepdim=True)
        exposure = torch.bincount(full.flatten(), minlength=scores.size(1)).double()
        rows = dict(
            ndcg=ndcg(without(scores, y), self.panel.grades[y]),
            own=(full == y[:, None]).any(1).float(),
            matched=(hits.sum(1).gather(1, full) > 0).float().mean(1),
            skill_share=share.gather(1, full).mean(1),
            family=(self.family[top] == self.family[y][:, None]).float().mean(1),
        )
        overall = dict(
            coverage=int((exposure > 0).sum()),
            degree=float(np.corrcoef(self.degree.numpy(), exposure.numpy())[0, 1]),
        )
        return {k: v.double().numpy() for k, v in rows.items()}, overall


def by_origin(values, y):
    """Average repeated draws first, so the occupation stays the unit of uncertainty."""
    order = sorted(set(y.tolist()))
    return np.stack([values[(y == j).numpy()].mean(0) for j in order])


def interval(delta, seed=1010):
    draws = np.random.default_rng(seed).integers(len(delta), size=(10000, len(delta)))
    low, high = np.percentile(delta[draws].mean(1), [TAIL, 100 - TAIL])
    return [float(delta.mean()), float(low), float(high)]


def previous(panel, origins):
    """The SK4 evaluation queries, rebuilt and checked against their published digest."""
    from ml.sk2.pretrain import development
    from ml.sk4.study import draw

    final = draw(development()[0])[1]
    lock = json.loads((SK4_DOC / "lock.json").read_bytes())
    assert digest(json.dumps(final).encode()) == lock["reserved"]
    lookup = {n["uid"]: i for i, n in enumerate(panel.nodes)}
    rows = [r for r in final if r[0] in origins and r[2] in lookup and r[3] in lookup]
    return (
        pad([r[1] for r in rows], LENGTH),
        pad([[lookup[r[2]], lookup[r[3]]] for r in rows], CONTEXT),
        torch.tensor([r[0] for r in rows]),
    )


def hidden(panel, origins):
    """One activity is stated. Careers sharing a second, unstated one are relevant."""
    sampler = Sampler(panel, 779)
    rows = []
    for j in origins:
        pair = sampler.pick(sampler.rows[j]["DWA"], 2)
        if len(pair) == 2:
            study = sampler.pick(sampler.rows[j]["Knowledge"], 1)
            rows.append((j, sampler.skills(j, 5), [*study, pair[0]], pair[1]))
    return (
        pad([r[1] for r in rows], LENGTH),
        pad([r[2] for r in rows], CONTEXT),
        torch.tensor([r[0] for r in rows]),
        torch.tensor([r[3] for r in rows]),
    )


def latency(fn, x, c):
    fn(x[:1], c[:1])
    times = []
    for i in range(200):
        start = perf_counter()
        fn(x[i : i + 1], c[i : i + 1])
        times.append(1000 * (perf_counter() - start))
    return [float(v) for v in np.percentile(times, [50, 95])]


@torch.no_grad()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="Score the reserved occupations")
    group = "test" if parser.parse_args().open else "development"
    target_file = DOC / ("results.json" if group == "test" else "readiness.json")
    assert not target_file.exists(), f"{target_file.name} was already written."
    torch.set_num_threads(4)
    lock = json.loads((DOC / "lock.json").read_bytes())
    assert digest((DOC / "protocol.md").read_bytes()) == lock["protocol"]
    assert digest((DOC / "final.md").read_bytes()) == lock["plan"]
    if group == "test":
        ready = json.loads((DOC / "readiness.json").read_bytes())
        assert ready["checkpoint"] == lock["checkpoint"] and all(ready["gates"].values())
    panel = load()
    origins = partition(len(panel.codes))[group]
    from backend.app.services.embeddings import encode, local_encoder

    semantic = torch.tensor(encode(local_encoder(), [n["name"] for n in panel.nodes]))
    existing = Existing(panel, semantic)
    measure = Measure(panel)
    models = {}
    for r in lock["runs"]:
        blob = (WORK / r["file"]).read_bytes()
        assert digest(blob) == r["sha256"]
        arm = r["arm"] if r["arm"] in ("gcn", "gmf", "evidence") else "joint"
        models[r["file"].split(".")[0]] = restore(load_file(WORK / r["file"]), arm)
    chosen = lock["selected"].split(".")[0]
    seed = 778 if group == "test" else 777
    tasks = {
        **probes(panel, origins, seed),
        "sk4_queries": previous(panel, set(origins)),
        "general": general(panel, origins, seed),
    }
    table, overall, primary = {}, {}, {}
    for task, (x, c, y) in tasks.items():
        outputs = batches(existing.scores, x, c)
        outputs |= {name: predict(m, x, c) for name, m in models.items()}
        for name, scores in outputs.items():
            assert scores.isfinite().all()
            rows, whole = measure(scores, x, c, y)
            table.setdefault(name, {})[task] = {k: float(v.mean()) for k, v in rows.items()}
            overall.setdefault(name, {})[task] = whole
            primary.setdefault(name, {})[task] = by_origin(rows["ndcg"], y)
    main_tasks = [t for t in tasks if t not in ("sk4_queries", "general")]
    average = {n: np.mean([v[t] for t in main_tasks], 0) for n, v in primary.items()}
    families = np.array([panel.codes[j][:2] for j in sorted(origins)])
    gain = average[chosen] - average["CC-SK4"]

    def arm(name):
        return np.mean([average[f"{name}-{s}"] for s in (42, 43, 44)], 0)

    x, c, y, target = hidden(panel, origins)
    relevant = measure.observed[target].scatter(1, y[:, None], 0)
    outputs = batches(existing.scores, x, c)
    outputs |= {name: predict(m, x, c) for name, m in models.items()}
    activity = {n: ndcg(without(s, y), relevant).double().numpy() for n, s in outputs.items()}
    comparisons = {
        name: interval(arm("joint") - arm(name))
        for name in ("gcn", "gmf", "evidence", "free", "randomized", "untranslated", "origin")
    }
    x, c, _ = tasks["five_context"]
    speed = latency(models[chosen], x, c)
    per_family = {
        f: [int((families == f).sum()), float(gain[families == f].mean())]
        for f in sorted(set(families))
    }
    against = {t: interval(primary[chosen][t] - primary["CC-SK4"][t]) for t in tasks}
    whole = interval(gain)

    def both(task, key, source=table):
        return source[chosen][task][key], source["CC-SK4"][task][key]

    gates = {
        "primary": whole[0] >= 0.03 and whole[1] > 0,
        "each_task": all(against[t][1] > 0 for t in main_tasks),
        "own_occupation": all(both(t, "own")[0] >= both(t, "own")[1] - 0.08 for t in main_tasks),
        "matched": all(both(t, "matched")[0] >= 0.95 for t in ("five", "five_context")),
        "coverage": all(
            both(t, "coverage", overall)[0] >= 0.9 * both(t, "coverage", overall)[1]
            for t in main_tasks
        ),
        "degree": all(
            both(t, "degree", overall)[0] <= both(t, "degree", overall)[1] + 0.05
            for t in main_tasks
        ),
        "families": all(v[1] >= -0.05 for v in per_family.values() if v[0] >= 8),
        "sk4_queries": against["sk4_queries"][1] > 0,
        "latency": speed[1] < 100,
        "general": against["general"][1] > 0,
    }
    record = dict(
        group=group,
        origins=len(origins),
        checkpoint=lock["checkpoint"],
        selected=chosen,
        primary={n: float(v.mean()) for n, v in average.items()},
        gain=whole,
        gain_by_task=against,
        components=comparisons,
        hidden_activity=dict(
            queries=len(y),
            ndcg={n: float(v.mean()) for n, v in activity.items()},
            gain=interval(activity[chosen] - activity["CC-SK4"]),
        ),
        families=per_family,
        latency_ms=speed,
        tasks=table,
        overall=overall,
        gates=gates,
        adopted=group == "test" and all(gates.values()),
    )
    target_file.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8", newline="\n")
    for name in ["CC-SK4", "CC-SK3", "Direct overlap", "Rarity overlap", "MiniLM", chosen]:
        print(f"{name:<18}", {t: round(table[name][t]["ndcg"], 4) for t in tasks})
    print("primary gain", whole, "\ncomponents", comparisons, "\ngates", gates)


if __name__ == "__main__":
    main()
