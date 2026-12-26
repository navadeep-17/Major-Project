"""Locked test comparison. Latencies exclude loading, mapping and sorting."""

import json
from collections import defaultdict
from time import perf_counter

import numpy as np
import torch
from safetensors.torch import load
from torch.nn.functional import normalize

from backend.app.repositories.occupation_facts import raw_tokens
from backend.app.services.embeddings import encode, local_encoder
from ml.skills.data import DOC, WORK, digest, read
from ml.skills.study import ranks, restore, sha, xy


@torch.no_grad()
def main():
    torch.set_num_threads(1)
    d = read()
    lock = json.loads((DOC / "lock.json").read_text(encoding="utf-8"))
    assert digest(d) == lock["split"]
    x, y = xy(d, "test")
    jobs = len(d["codes"])
    names = [n["name"] for n in d["nodes"]]
    edges = [set() for _ in range(jobs)]
    for j, _, i, *_ in d["train"]:
        edges[j].add(i)
    words = [set(raw_tokens(n)) for n in names]

    def union(ids):
        return set().union(*(words[k] for k in ids))

    output = []
    values = defaultdict(list)
    keys = ["P5", "R5", "NDCG5", "MRR"]

    def measure(method, fn, seed=None):
        fn(x[:2])
        t = perf_counter()
        s = fn(x)
        ms = (perf_counter() - t) * 1000 / len(x)
        rank = ranks(s, y).double()
        hit = (rank <= 5).double()
        a = torch.stack([hit / 5, hit, hit / (rank + 1).log2(), 1 / rank], 1).numpy()
        values[method].append(a)
        coverage = s.argsort(descending=True, stable=True)[:, :5].unique().numel() / jobs
        output.append(
            dict(
                method=method,
                seed=seed,
                coverage=coverage,
                ms=ms,
                **dict(zip(keys, a.mean(0), strict=True)),
            )
        )

    measure("uniform", lambda q: torch.zeros(len(q), jobs))

    def overlap(q, fn, sets):
        return torch.tensor([[len(a & b) for b in sets] for a in map(fn, q.tolist())])

    lex = list(map(union, edges))
    measure("lexical", lambda q: overlap(q, union, lex))
    measure("direct", lambda q: overlap(q, set, edges))
    v = torch.tensor(encode(local_encoder(), names))
    jobs_v = normalize(torch.stack([v[sorted(ids)].mean(0) for ids in edges]))
    measure("MiniLM", lambda q: normalize(v[q].mean(1)) @ jobs_v.T)
    for run in lock["runs"]:
        blob = (WORK / run["file"]).read_bytes()
        assert sha(blob) == run["sha256"]
        model = restore(load(blob))
        model.arm = run["arm"]
        measure(model.arm, model, run["seed"])
    rng = np.random.default_rng(918)
    idx = rng.integers(len(x), size=(2000, len(x)))
    joint = np.mean(values["joint"], 0)
    summary = {}
    for method, rows in values.items():
        a = np.mean(rows, 0)

        def intervals(z):
            return dict(
                zip(
                    keys, np.percentile(z[idx].mean(1), [2.5, 97.5], axis=0).T.tolist(), strict=True
                )
            )

        means = {
            k: np.mean([b[k] for b in output if b["method"] == method])
            for k in [*keys, "coverage", "ms"]
        }
        summary[method] = dict(**means, ci=intervals(a), joint_minus_method=intervals(joint - a))
        print(method, *(round(v, 5) for v in means.values()))
    (DOC / "results.json").write_text(
        json.dumps(dict(summary=summary, runs=output), indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
