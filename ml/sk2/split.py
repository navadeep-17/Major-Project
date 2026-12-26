"""Partition verified public observations once before any training."""

import json
import random
from collections import Counter, defaultdict
from itertools import combinations

import numpy as np

from ml.sk2.source import DOC, WORK, sha, source
from ml.skills.data import REL, CatalogueRepository, GraphIndex, get_settings, graph_from_snapshot


def known(d):
    snap = CatalogueRepository(get_settings().catalogue_path).snapshot()
    assert snap.generation == d["generation"]
    graph = GraphIndex.build(graph_from_snapshot(snap))
    jobs = {c: i for i, c in enumerate(d["codes"])}
    full = {}
    for i, n in enumerate(d["nodes"]):
        assert graph.nodes[n["uid"]] == n
        for e in graph.incoming[n["uid"]]:
            code = graph.nodes[e["source_uid"]]["occupation_id"]
            if code in jobs:
                p = e["properties"]
                full.setdefault(
                    (jobs[code], i), [REL.index(e["type"]), p["source_file"], p["source_row"]]
                )
    assert len(full) == 68308
    return full


def threshold(a, b):
    return 2 if a == b == 3 else max(3, min(a, b) - 1)


class Block:
    def __init__(self):
        self.index = defaultdict(set)
        self.exact = set()

    def accepts(self, ids):
        if tuple(ids) in self.exact:
            return False
        for size, sets in self.index.items():
            k = threshold(size, len(ids))
            if any(t in sets for t in combinations(ids, k)):
                return False
        return True

    def extend(self, queries):
        for _, ids in queries:
            for k in {threshold(len(ids), i) for i in range(3, 10)}:
                self.index[len(ids)].update(combinations(ids, k))


def create(d):
    rng = random.Random(2802)
    n = len(d["codes"])
    groups = defaultdict(list)
    for j, c in enumerate(d["codes"]):
        groups[c[:2]].append(j)
    parts = {"validation": [], "final": []}
    for group in groups.values():
        rng.shuffle(group)
        offset = rng.randrange(2)
        for pos, j in enumerate(group):
            parts[list(parts)[(pos + offset) % 2]].append(j)
    jobs = [[] for _ in range(n)]
    degree = Counter()
    for j, _r, i, *_ in d["train"]:
        jobs[j].append(i)
        degree[i] += 1
    skill = {i for i, node in enumerate(d["nodes"]) if node["kind"] in ("Skill", "Software")}
    blocked = Block()
    queries = {}
    owner = {}

    def draw(j, ids, k):
        if k < 3 or len(ids) < k or not skill.intersection(ids):
            return []
        for _ in range(80):
            x = sorted(rng.sample(ids, k))
            if skill.intersection(x) and blocked.accepts(x):
                blocked.exact.add(tuple(x))
                return x
        return []

    for part, js in parts.items():
        rng.shuffle(js)
        queries[part] = []
        for pos, j in enumerate(js):
            keys = [i for i in jobs[j] if degree[i] > 2]
            k = (3, 6, 9)[pos % 3]
            if len(jobs[j]) - k < 6:
                continue
            x = draw(j, keys, k)
            if x:
                queries[part].append([j, x])
                for i in x:
                    owner[j, i] = part
                degree.subtract(x)
        blocked.extend(queries[part])
    queries["train"] = []
    order = list(range(n))
    rng.shuffle(order)
    for j in order:
        available = [i for i in jobs[j] if (j, i) not in owner]
        keys = [i for i in available if degree[i] > 2]
        pool = draw(j, keys, min(12, len(available) - 6, len(keys)))
        if not pool:
            continue
        # Pool is a set of observations, not itself necessarily a query.
        blocked.exact.remove(tuple(pool))
        for i in pool:
            owner[j, i] = "train"
        degree.subtract(pool)
        for k in (6, 3, 9) * 4:
            x = draw(j, pool, min(k, len(pool)))
            if x:
                queries["train"].append([j, x])
    blocked.extend(queries["train"])
    queries["visible"] = []
    for j, _ in queries["final"]:
        x = draw(j, [i for i in jobs[j] if (j, i) not in owner], 6)
        if x:
            queries["visible"].append([j, x])
    edges = {k: [] for k in ("graph", "train", "validation", "final")}
    for row in d["train"]:
        edges[owner.get((row[0], row[2]), "graph")].append(row)
    return edges, queries


def audit(d, edges, q):
    full = known(d)
    pairs = {part: {(j, i) for j, _, i, *_ in rows} for part, rows in edges.items()}
    assert set.union(*pairs.values()) == {(j, i) for j, _, i, *_ in d["train"]}
    assert sum(map(len, pairs.values())) == len(d["train"])
    assert all(full[j, i] == [r, f, row] for rows in edges.values() for j, r, i, f, row in rows)
    support = Counter(i for _, i in pairs["graph"])
    assert len(support) == len(d["nodes"])
    assert all(support[i] >= 2 for j, i in set.union(*pairs.values()) - pairs["graph"])
    assert min(Counter(j for j, _ in pairs["graph"]).get(j, 0) for j in range(len(d["codes"]))) >= 6
    assert not {j for j, _ in q["validation"]} & {j for j, _ in q["final"]}
    block = Block()
    report = {}
    for name, rows in q.items():
        allowed = pairs["graph" if name == "visible" else name]
        for j, ids in rows:
            assert sorted(set(ids)) == ids and block.accepts(ids)
            assert any(d["nodes"][i]["kind"] in ("Skill", "Software") for i in ids)
            assert all((j, i) in allowed for i in ids)
            block.exact.add(tuple(ids))
        block.extend(rows)
        counts = Counter(j for j, _ in rows)
        report[name] = dict(
            queries=len(rows),
            length=Counter(len(x) for _, x in rows),
            origins=len(counts),
            per_job=Counter(counts.values()),
            concepts=len({i for _, ids in rows for i in ids}),
            types=Counter(d["nodes"][i]["kind"] for _, ids in rows for i in ids),
            soc=Counter(d["codes"][j][:2] for j, _ in rows),
        )
    mask = np.zeros((len(d["codes"]), len(d["codes"]) + len(d["nodes"])), dtype=bool)
    for j, i in full:
        mask[j, len(d["codes"]) + i] = True
    return mask, dict(
        edges={k: len(v) for k, v in edges.items()},
        relations=Counter(REL[r] for j, r, *_ in edges["graph"]),
        queries=report,
        blocked=int(mask.sum()),
        concepts=len(support),
        jobs=len(mask),
    )


def main():
    d = source()
    e, q = create(d)
    mask, report = audit(d, e, q)
    WORK.mkdir(parents=True, exist_ok=True)

    def write(name, data):
        (WORK / name).write_text(json.dumps(data), encoding="utf-8", newline="\n")

    np.save(WORK / "mask.npy", mask)
    write("development.json", dict(graph=e["graph"], train=q["train"], validation=q["validation"]))
    write("sealed.json", dict(final=q["final"], visible=q["visible"]))
    write("provenance.json", e)
    report["hashes"] = {
        f: sha(WORK / f) for f in ["mask.npy", "development.json", "sealed.json", "provenance.json"]
    }
    path = DOC / "audit.json"
    text = json.dumps(report, indent=2) + "\n"
    if path.exists():
        assert path.read_text(encoding="utf-8") == text
    else:
        path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
