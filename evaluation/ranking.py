"""Repeat the published CC-SK10 evaluation and compare every figure with its record.

The adoption decision was made once, against CC-SK4, and is stored in evaluation/records. This
replays the same queries through the served model, the controls trained beside it and three
methods without training. It writes nothing. CC-SK4 is retired, so its figures are read from
the record. The 322 occupations were already opened by that decision, so nothing may be tuned
on this output.
"""

import argparse
import json

import numpy as np
import torch
from safetensors.torch import load_file
from torch.nn import functional as F

from ml.data import LOCK, MODEL, RECORDS, digest, general, load, partition, probes
from ml.model import restore
from ml.train import ARMS, SEEDS, ndcg, predict, without

SHOWN = 8
# The final study was the third of its family, so its 5% error rate is split three ways.
FINAL = dict(tail=2.5 / 3, seed=1010)
RECORD = {"final": "results.json", "development": "readiness.json"}
CLOSE = 1e-4


def by_origin(values, y):
    """Average repeated draws first, so the occupation stays the unit of uncertainty."""
    return np.stack([values[(y == j).numpy()].mean(0) for j in sorted(set(y.tolist()))])


def interval(delta, tail, seed):
    draws = np.random.default_rng(seed).integers(len(delta), size=(10000, len(delta)))
    low, high = np.percentile(delta[draws].mean(1), [tail, 100 - tail])
    return [float(delta.mean()), float(low), float(high)]


class Measure:
    def __init__(self, model, panel):
        self.observed, self.grades = model.observed, panel.grades
        self.degree = self.observed.sum(0)
        self.family = torch.tensor([int(c[:2]) for c in panel.codes])

    def __call__(self, scores, x, c, y):
        top = without(scores, y).argsort(dim=1, descending=True, stable=True)[:, :SHOWN]
        full = scores.argsort(dim=1, descending=True, stable=True)[:, :SHOWN]
        every = torch.cat([x, c], 1)
        hits = self.observed[every.clamp_min(0)] * (every >= 0)[..., None]
        skill = self.observed[x.clamp_min(0)] * (x >= 0)[..., None]
        share = skill.sum(1) / (x >= 0).sum(1, keepdim=True)
        shown = torch.bincount(full.flatten(), minlength=scores.size(1)).double()
        rows = dict(
            ndcg=ndcg(without(scores, y), self.grades[y]),
            own=(full == y[:, None]).any(1).float(),
            matched=(hits.sum(1).gather(1, full) > 0).float().mean(1),
            skill_share=share.gather(1, full).mean(1),
            family=(self.family[top] == self.family[y][:, None]).float().mean(1),
        )
        whole = dict(
            coverage=int((shown > 0).sum()),
            degree=float(np.corrcoef(self.degree.numpy(), shown.numpy())[0, 1]),
        )
        return {k: v.double().numpy() for k, v in rows.items()}, whole


def untrained(model, panel):
    """Overlap counts, and text similarity when the MiniLM encoder is installed."""

    def pooled(x, c, table, rare=False):
        every = torch.cat([x, c], 1)
        weight = (every >= 0).float()
        at = every.clamp_min(0)
        weight = weight * model.idf[at] if rare else weight
        return torch.einsum("bl,bld->bd", weight, table[at]) / weight.sum(1, keepdim=True)

    methods = {
        "Direct overlap": lambda x, c: pooled(x, c, model.observed),
        "Rarity overlap": lambda x, c: pooled(x, c, model.observed, rare=True),
    }
    from backend.app.services.embeddings import EmbeddingsUnavailable, encode, local_encoder

    try:
        vectors = torch.tensor(encode(local_encoder(), [n["name"] for n in panel.nodes]))
    except EmbeddingsUnavailable:
        return methods
    roots = F.normalize(model.observed.T @ vectors)
    methods["MiniLM"] = lambda x, c: F.normalize(pooled(x, c, vectors)) @ roots.T
    return methods


def gap(ours, theirs):
    """Largest difference between two records of the same shape."""
    if isinstance(ours, dict):
        return max(gap(v, theirs[k]) for k, v in ours.items())
    if isinstance(ours, list):
        return max(gap(a, b) for a, b in zip(ours, theirs, strict=True))
    return abs(ours - theirs)


@torch.no_grad()
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=list(RECORD), default="final")
    group = parser.parse_args().group
    torch.set_num_threads(4)
    record = json.loads((RECORDS / RECORD[group]).read_bytes())
    lock = json.loads(LOCK.read_bytes())
    panel = load()
    blob = (MODEL / "model.safetensors").read_bytes()
    published = digest(blob) == lock["checkpoint"]
    model = restore(load_file(MODEL / "model.safetensors"))
    chosen = lock["selected"].split(".")[0]
    methods = untrained(model, panel) | {chosen: lambda x, c: predict(model, x, c)}
    # The controls exist only after a full training run, python -m ml.train.
    for r in lock["runs"]:
        path, name = MODEL / r["file"], r["file"].split(".")[0]
        if name != chosen and path.exists() and digest(path.read_bytes()) == r["sha256"]:
            arm = r["arm"] if r["arm"] in ("gcn", "gmf", "evidence") else "joint"
            control = restore(load_file(path), arm)
            methods[name] = lambda x, c, control=control: predict(control, x, c)
    origins = partition(len(panel.codes))["test" if group == "final" else group]
    seed = 778 if group == "final" else 777
    main_tasks = probes(panel, origins, seed)
    tasks = {**main_tasks, "general": general(panel, origins, seed)}
    measure = Measure(model, panel)
    table, overall, primary = {}, {}, {}
    for task, (x, c, y) in tasks.items():
        for name, method in methods.items():
            batches = zip(x.split(64), c.split(64), strict=True)
            scores = torch.cat([method(a, b) for a, b in batches])
            assert scores.isfinite().all()
            rows, whole = measure(scores, x, c, y)
            table.setdefault(name, {})[task] = {k: float(v.mean()) for k, v in rows.items()}
            overall.setdefault(name, {})[task] = whole
            if task in main_tasks:
                primary.setdefault(name, []).append(by_origin(rows["ndcg"], y))
    average = {name: np.mean(v, 0) for name, v in primary.items()}
    if not published:
        del table[chosen], overall[chosen]
    worst = max(gap(table, record["tasks"]), gap(overall, record["overall"]))
    print(f"{'NDCG@8':<18}" + "".join(f"{t:>14}" for t in tasks) + f"{'mean':>10}")
    shown = {"CC-SK4 (recorded)": record["tasks"]["CC-SK4"]} | {
        name: table[name]
        for name in ("MiniLM", "Direct overlap", "Rarity overlap")
        if name in table
    }
    if published:
        shown["CC-SK10"] = table[chosen]
    for name, row in shown.items():
        values = [row[t]["ndcg"] for t in tasks]
        mean = sum(row[t]["ndcg"] for t in main_tasks) / len(main_tasks)
        print(f"{name:<18}" + "".join(f"{v:14.4f}" for v in values) + f"{mean:10.4f}")
    if all(f"{arm}-{s}" in average for arm in ARMS for s in SEEDS) and published:

        def arm(name):
            return np.mean([average[f"{name}-{s}"] for s in SEEDS], 0)

        parts = {a: interval(arm("joint") - arm(a), **FINAL) for a in ARMS if a != "joint"}
        worst = max(worst, gap(parts, record["components"]))
        print("\nJoint model minus each control, mean of three seeds, 98.33% interval")
        for name, (mean, low, high) in parts.items():
            print(f"{name:<18}{mean:+.4f} ({low:+.4f} to {high:+.4f})")
    else:
        print("\nControls not compared. They need the published model and python -m ml.train.")
    print(
        f"\n{len(methods)} methods, {len(origins)} occupations. Largest gap to record {worst:.1e}"
    )
    # Another processor may break ties differently, so only the published model is held to it.
    if published and worst > CLOSE:
        raise SystemExit("These figures differ from the published record.")


if __name__ == "__main__":
    main()
