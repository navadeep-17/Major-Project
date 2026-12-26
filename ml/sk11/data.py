"""One occupational graph, role-specific relevance labels and student-like queries.

Three published O*NET tables say when two careers are alike, each in its own sense:
related (tasks, knowledge and titles), changers (similar skills and experience, little extra
preparation) and starters (similar general capabilities and interests). They are labels only.
They are never an edge, a feature or a student input.
"""

import csv
import math
import random
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property

import torch

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.repositories.occupation_facts import label_key
from backend.app.services.context_graph import available, graph
from backend.app.services.graph_service import graph_from_snapshot
from backend.app.services.ranking.graph import GraphIndex
from ml.sk10.data import GRADE, KINDS, RELATIONS, pad, partition
from ml.skills.data import REL

DOC = PROJECT_ROOT / "docs/skill_model/sk11"
WORK = PROJECT_ROOT / "private/cc-sk11"
LABELS = WORK / "labels"
HAVE, KNOW, WANT = 15, 4, 6  # Padded lengths: skills and tools held, areas studied, aims.
LABEL_KINDS = ("related", "changers", "starters")


@dataclass(frozen=True)
class Panel:
    generation: str
    codes: list
    nodes: list
    edges: dict  # (occupation, concept) -> (relation, strength in 0..1)
    grades: dict  # label kind -> occupations x occupations

    @cached_property
    def triples(self):
        return torch.tensor([[j, r, i] for (j, i), (r, _) in self.edges.items()])

    @cached_property
    def strength(self):
        return torch.tensor([v for _, v in self.edges.values()])

    @cached_property
    def degree(self):
        return torch.bincount(self.triples[:, 2], minlength=len(self.nodes))

    @cached_property
    def kind(self):
        return torch.tensor([KINDS.get(n["kind"], 3) for n in self.nodes])


def concepts(snapshot):
    """Every concept with one meaning per name. A tool filed twice is still one tool."""
    index = GraphIndex.build(graph_from_snapshot(snapshot))
    named = defaultdict(list)
    for uid in sorted(index.incoming):
        if len(index.nodes[uid]["name"]) <= 120:
            named[label_key(index.nodes[uid]["name"])].append(uid)
    jobs, nodes = defaultdict(dict), []
    for uids in named.values():
        if len(uids) > 1 and any(index.nodes[u]["kind"] != "Software" for u in uids):
            continue
        main = max(uids, key=lambda u: (len(index.incoming[u]), u))
        nodes.append(dict(index.nodes[main], uids=uids))
        for uid in uids:
            for e in index.incoming[uid]:
                jobs[index.nodes[e["source_uid"]]["occupation_id"]].setdefault(main, e)
    return nodes, jobs


def related(table, position, walk):
    """Published order, 1 to 10, as a grade from 3 down to .3. Codes follow the 2019 taxonomy."""
    grades = torch.zeros(len(position), len(position))
    for origin, target, rank in table:
        for a in walk.get(origin, ()):
            for b in walk.get(target, ()):
                if a in position and b in position and a != b:
                    at = position[a], position[b]
                    grades[at] = max(grades[at].item(), 3 * (11 - int(rank)) / 10)
    return grades


def published(position):
    def rows(name, delimiter):
        with open(LABELS / name, encoding="utf-8-sig", newline="") as f:
            return list(csv.reader(f, delimiter=delimiter))[1:]

    walk = defaultdict(set)
    for old, _, new, _ in rows("2010_to_2019_Crosswalk.csv", ","):
        walk[old].add(new)
    return {
        name: related(rows(f"Career {name.title()} Matrix.txt", "\t"), position, walk)
        for name in ("changers", "starters")
    }


def load(snapshot=None, codes=None):
    from ml.sk10.data import load as panel_of_sk10

    snapshot = snapshot or CatalogueRepository(get_settings().catalogue_path).snapshot()
    codes = codes or panel_of_sk10(snapshot).codes
    position = {c: j for j, c in enumerate(codes)}
    nodes, jobs = concepts(snapshot)
    seen = set().union(*(jobs[c] for c in codes))
    nodes = [n for n in nodes if n["uid"] in seen]
    lookup = {n["uid"]: i for i, n in enumerate(nodes)}
    edges = {}
    for j, code in enumerate(codes):
        for uid, e in jobs[code].items():
            p = e["properties"]
            # Software and interests carry presence only. No importance is invented.
            value = p["value"] / 5 if p.get("scale_id") == "IM" else 1.0
            edges[j, lookup[uid]] = (REL.index(e["type"]), value)
    overlay = graph()
    grades = torch.zeros(len(codes), len(codes))
    for j, code in enumerate(codes):
        for row in overlay["rows"][code]:
            kind, _, name = row["key"].partition(":")
            if kind == "Occupation" and name in position:
                grades[j, position[name]] = GRADE[row["tier"]]
            if kind not in ("Knowledge", "DWA") or not available(row):
                continue
            value = 1.0
            if kind == "Knowledge":
                if row["value"] < 3:
                    continue
                value = (row["value"] - 1) / 4
            if row["key"] not in lookup:
                lookup[row["key"]] = len(nodes)
                name = overlay["nodes"][row["key"]]["name"]
                nodes.append(dict(kind=kind, name=name, uid=row["key"], uids=[row["key"]]))
            edges.setdefault((j, lookup[row["key"]]), (6 if kind == "Knowledge" else 7, value))
    labels = dict(related=grades, **published(position))
    return Panel(snapshot.generation, codes, nodes, dict(sorted(edges.items())), labels)


class Sampler:
    """Partial profiles a student could plausibly report, each term with its role."""

    def __init__(self, panel, seed, allowed=None):
        self.rng = random.Random(seed)
        kinds = ("Skill", "Software", "Knowledge", "DWA", "Other")
        self.rows = [{k: [] for k in kinds} for _ in panel.codes]
        degree = panel.degree.tolist()
        for (j, i), (_, value) in panel.edges.items():
            if allowed is not None and not allowed[i]:
                continue
            kind = panel.nodes[i]["kind"]
            if kind == "Software":
                value = math.sqrt(degree[i])  # Familiar tools are reported more often.
            if kind == "DWA" and degree[i] < 3:
                continue
            self.rows[j][kind if kind in self.rows[j] else "Other"].append((i, value))
        self.common = [
            i
            for i, n in enumerate(panel.nodes)
            if n["kind"] in ("Skill", "Software") and degree[i] >= 20
        ]

    def pick(self, rows, count):
        rows = list(rows)
        chosen = []
        for _ in range(min(count, len(rows))):
            at = self.rng.choices(range(len(rows)), [w for _, w in rows])[0]
            chosen.append(rows.pop(at)[0])
        return chosen

    def skills(self, j, count):
        rows = self.rows[j]
        general = sum(self.rng.random() < 0.5 for _ in range(count))
        ids = self.pick(rows["Skill"], general)
        ids += self.pick(rows["Software"], count - len(ids))
        rest = [r for r in rows["Skill"] if r[0] not in ids]
        return ids + self.pick(rest, count - len(ids))

    def held(self, j):
        rng = self.rng
        count = rng.randint(1, 8) if rng.random() < 0.8 else rng.randint(9, HAVE - 1)
        ids = self.skills(j, count)
        if rng.random() < 0.3:  # Students also hold skills unrelated to one occupation.
            ids = list(dict.fromkeys([*ids, rng.choice(self.common)]))
        return ids

    def aims(self, j, count, tools=True):
        """What a student says they want: activities, areas, skills to learn, broad interests."""
        rows, ids = self.rows[j], []
        kinds = ("DWA", "Knowledge", "Other", "Skill", "Software")
        weights = (0.45, 0.25, 0.1, 0.1, 0.1) if tools else (0.55, 0.3, 0.15, 0, 0)
        for _ in range(count):
            kind = self.rng.choices(kinds, weights)[0]
            ids += self.pick([r for r in rows[kind] if r[0] not in ids], 1)
        return ids

    def training(self, j, label):
        """What a query contains follows what its label is about."""
        rng = self.rng
        if label == "changers":
            return self.held(j), self.pick(self.rows[j]["Knowledge"], rng.choice((0, 0, 1, 2))), []
        if label == "starters":
            skills = self.pick(self.rows[j]["Skill"], rng.randint(1, 3))
            return skills, [], self.aims(j, rng.randint(1, 4))
        studied = self.pick(self.rows[j]["Knowledge"], rng.choice((0, 0, 1, 2)))
        return self.held(j), studied, self.aims(j, rng.choice((0, 0, 1, 2)))


TASKS = {
    # name: (skills and tools, areas studied, aims, label)
    "five": (5, 0, 0, "related"),
    "five_context": (5, 1, 1, "related"),
    "two": (2, 0, 0, "related"),
    "two_context": (2, 1, 1, "related"),
    "prepared": (5, 1, 0, "changers"),
    "aspiring": (1, 0, 3, "starters"),
}


def probes(panel, origins, seed, repeats=3, allowed=None):
    """Fixed queries. `allowed` limits them to concepts that every compared method has."""
    tasks = {}
    for name, (count, studied, aims, label) in TASKS.items():
        sampler = Sampler(panel, seed, allowed)
        rows = []
        for j in origins:
            if not panel.grades[label][j].any():
                continue
            for _ in range(repeats):
                held = (
                    sampler.pick(sampler.rows[j]["Skill"], 1)
                    if name == "aspiring"
                    else sampler.skills(j, count)
                )
                known = sampler.pick(sampler.rows[j]["Knowledge"], studied)
                wanted = (
                    sampler.aims(j, aims, tools=False)
                    if name == "aspiring"
                    else sampler.pick(sampler.rows[j]["DWA"], aims)
                )
                rows.append((j, held, known, wanted))
        student = tuple(
            pad([r[k] for r in rows], width) for k, width in ((1, HAVE), (2, KNOW), (3, WANT))
        )
        tasks[name] = (student, torch.tensor([r[0] for r in rows]), label)
    return tasks


__all__ = ["RELATIONS", "Panel", "Sampler", "load", "partition", "probes"]
