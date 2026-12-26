"""Construct public occupational query sets before fitting anything."""

import hashlib
import json
import random
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.repositories.occupation_facts import label_key
from backend.app.services.graph_service import RELATIONSHIPS, graph_from_snapshot
from backend.app.services.ranking.graph import GraphIndex

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/skill_model"
WORK = ROOT / "private/cc-sk1/masked"
REL = list(RELATIONSHIPS.values())


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def screen(snapshot):
    """Occupations and unambiguous concepts eligible for ranking, with every source row."""
    index = GraphIndex.build(graph_from_snapshot(snapshot))
    labels = Counter(index.label_keys.values())
    jobs = defaultdict(dict)
    for uid, edges in sorted(index.incoming.items()):
        name = index.nodes[uid]["name"]
        if len(name) > 120 or labels[label_key(name)] != 1:
            continue
        for e in edges:
            job = index.nodes[e["source_uid"]]["occupation_id"]
            jobs[job].setdefault(uid, e)
    codes = sorted(
        c
        for c, d in jobs.items()
        if len(d) >= 12 and any(REL.index(e["type"]) in (2, 3, 5) for e in d.values())
    )
    uids = sorted(set().union(*(jobs[c] for c in codes)))
    return codes, [index.nodes[u] for u in uids], [jobs[c] for c in codes]


def build():
    snapshot = CatalogueRepository(get_settings().catalogue_path).snapshot()
    codes, nodes, jobs = screen(snapshot)
    lookup = {n["uid"]: i for i, n in enumerate(nodes)}

    def source(e):
        p = e["properties"]
        return [REL.index(e["type"]), p["source_file"], p["source_row"]]

    observations = [{lookup[u]: source(e) for u, e in d.items()} for d in jobs]
    degree = Counter(k for d in observations for k in d)
    rng = random.Random(2826)
    order = list(range(len(codes)))
    rng.shuffle(order)
    queries = {k: [] for k in ("train", "validation", "test")}
    train = []
    reserved = []
    seen = set()

    def draw(j, keys):
        if len(keys) < 6 or not any(observations[j][i][0] in (2, 3, 5) for i in keys):
            return []
        for _ in range(100):
            ids = sorted(rng.sample(keys, 6))
            if not any(observations[j][i][0] in (2, 3, 5) for i in ids):
                continue
            subsets = set(combinations(ids, 5))
            if not subsets & seen:
                seen.update(subsets)
                return ids
        return []

    for pos, j in enumerate(order):
        eligible = [i for i in observations[j] if degree[i] >= 3]
        held = draw(j, eligible)
        if held:
            queries["validation" if pos < len(codes) // 2 else "test"].append([j, held])
            degree.subtract(held)
        for i, (r, file, row) in observations[j].items():
            (reserved if i in held else train).append([j, r, i, file, row])
    masked = {(j, i) for j, _, i, *_ in reserved}
    for j, d in enumerate(observations):
        keys = [i for i in d if (j, i) not in masked]
        for _ in range(3):
            ids = draw(j, keys)
            if ids:
                queries["train"].append([j, ids])
    return dict(
        generation=snapshot.generation,
        codes=codes,
        nodes=nodes,
        train=train,
        reserved=reserved,
        queries=queries,
    )


def audit(data):
    q = data["queries"]
    edges = {(j, i) for j, r, i, *_ in data["train"]}
    withheld = {(j, i) for j, r, i, *_ in data["reserved"]}
    assert not edges & withheld
    uses = Counter(i for _, i in edges)
    assert all(uses[i] >= 2 for _, i in withheld)
    required = {
        (j, i) for part in ("train", "reserved") for j, r, i, *_ in data[part] if r in (2, 3, 5)
    }
    assert all(any((j, i) in required for i in ids) for rows in q.values() for j, ids in rows)
    assert all(
        file and row >= 2 for part in ("train", "reserved") for _, _, _, file, row in data[part]
    )
    assert len(edges) == len(data["train"])
    assert withheld == {
        (j, i) for split in ["validation", "test"] for j, ids in q[split] for i in ids
    }
    assert not {j for j, _ in q["validation"]} & {j for j, _ in q["test"]}
    assert {j for j, _ in edges} == set(range(len(data["codes"])))
    assert {i for _, i in edges} == set(range(len(data["nodes"])))
    seen = set()
    for split, rows in q.items():
        assert rows
        for j, ids in rows:
            assert len(set(ids)) == 6 and sorted(ids) == ids
            assert all((j, i) in (edges if split == "train" else withheld) for i in ids)
            subsets = set(combinations(ids, 5))
            assert not subsets & seen
            seen.update(subsets)
    return dict(
        sha256=digest(data),
        generation=data["generation"],
        occupations=len(data["codes"]),
        concepts=len(data["nodes"]),
        training_edges=len(edges),
        reserved=len(withheld),
        relations=Counter(REL[r] for j, r, i, *_ in data["train"]),
        profiles={k: len(v) for k, v in q.items()},
        training_origins=len(set(j for j, _ in q["train"])),
    )


def read():
    data = json.loads((WORK / "split.json").read_text(encoding="utf-8"))
    if audit(data) != json.loads((DOC / "audit.json").read_text(encoding="utf-8")):
        raise ValueError("Split changed")
    return data


if __name__ == "__main__":
    data = build()
    result = audit(data)
    if result != json.loads((DOC / "audit.json").read_bytes()):
        raise ValueError("Source/split mismatch")
    print(result)
    WORK.mkdir(mode=0o700, parents=True, exist_ok=True)
    (WORK / "split.json").write_text(json.dumps(data), encoding="utf-8", newline="\n")
