"""One typed occupational graph, curated relatedness labels and student-like queries.

Relatedness is O*NET's published Related Occupations table. It supplies relevance grades
only. It is never an edge, a feature or a student input.
"""

import hashlib
import math
import os
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import cached_property

import torch

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.repositories.occupation_facts import label_key
from backend.app.services.context_graph import available, graph
from backend.app.services.graph_service import RELATIONSHIPS, GraphIndex, graph_from_snapshot

LOCK = PROJECT_ROOT / "ml/locks/model.json"
RECORDS = PROJECT_ROOT / "evaluation/records"
MODEL = PROJECT_ROOT / "storage/model"
REL = list(RELATIONSHIPS.values())
RELATIONS = [*REL, "HAS_KNOWLEDGE", "MAPS_TO_DWA"]
GRADE = {"Primary-Short": 3.0, "Primary-Long": 2.0, "Supplemental": 1.0}
# The occupation that supplied a query is relevant too, at four times the closest related tier.
ORIGIN = 12.0
KINDS = {"Skill": 0, "Software": 1, "Knowledge": 2}
DIRECTION = 3
LENGTH = 16
CONTEXT = 4


def digest(data):
    return hashlib.sha256(data).hexdigest()


def private_write(path, data):
    with open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
        f.write(data)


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


@dataclass(frozen=True)
class Panel:
    generation: str
    codes: list
    nodes: list
    edges: dict  # (occupation, concept) -> (relation, strength in 0..1)
    grades: torch.Tensor

    @property
    def triples(self):
        return torch.tensor([[j, r, i] for (j, i), (r, _) in self.edges.items()])

    @property
    def strength(self):
        return torch.tensor([v for _, v in self.edges.values()])

    @cached_property
    def degree(self):
        return torch.bincount(self.triples[:, 2], minlength=len(self.nodes))

    @cached_property
    def kind(self):
        return torch.tensor([KINDS.get(n["kind"], DIRECTION) for n in self.nodes])


def load(snapshot=None):
    snapshot = snapshot or CatalogueRepository(get_settings().catalogue_path).snapshot()
    codes, nodes, jobs = screen(snapshot)
    nodes = [dict(n) for n in nodes]
    position = {c: j for j, c in enumerate(codes)}
    lookup = {n["uid"]: i for i, n in enumerate(nodes)}
    edges = {}
    for j, observed in enumerate(jobs):
        for uid, e in observed.items():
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
                nodes.append(
                    dict(kind=kind, name=overlay["nodes"][row["key"]]["name"], uid=row["key"])
                )
            edges.setdefault((j, lookup[row["key"]]), (6 if kind == "Knowledge" else 7, value))
    return Panel(snapshot.generation, codes, nodes, dict(sorted(edges.items())), grades)


def partition(jobs):
    """Occupations whose labels may be fitted, used for selection, and scored once.

    The groups opened by the first two evaluations train the model. The last 322 occupations
    were never scored as held out and are reserved for the final evaluation.
    """
    order = list(range(jobs))
    random.Random(10010).shuffle(order)
    rest, development, first = order[:552], order[552:690], order[690:]
    random.Random(10011).shuffle(rest)
    return dict(train=rest[:230] + first, development=development, test=rest[230:])


def pad(rows, width):
    return torch.tensor([r[:width] + [-1] * (width - len(r)) for r in rows])


class Sampler:
    """Draw partial profiles a student could plausibly report for one occupation."""

    def __init__(self, panel, seed):
        self.rng = random.Random(seed)
        self.rows = [
            {k: [] for k in ("Skill", "Software", "Knowledge", "DWA", "Other")} for _ in panel.codes
        ]
        degree = panel.degree.tolist()
        for (j, i), (_, value) in panel.edges.items():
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

    def training(self, j):
        rng = self.rng
        count = rng.randint(1, 8) if rng.random() < 0.8 else rng.randint(9, LENGTH - 1)
        ids = self.skills(j, count)
        if rng.random() < 0.3:  # Students also hold skills unrelated to one occupation.
            ids = list(dict.fromkeys([*ids, rng.choice(self.common)]))
        context = self.pick(self.rows[j]["Knowledge"], rng.choice((0, 0, 1, 2)))
        context += self.pick(self.rows[j]["DWA"], rng.choice((0, 0, 1, 2)))
        if len(context) < CONTEXT and rng.random() < 0.15:
            context += self.pick(self.rows[j]["Other"], 1)
        return ids, context

    def probe(self, j, count, context):
        ids = self.skills(j, count)
        extra = self.pick(self.rows[j]["Knowledge"], 1) + self.pick(self.rows[j]["DWA"], 1)
        return ids, extra if context else []


TASKS = {
    "five": (5, False),
    "five_context": (5, True),
    "two": (2, False),
    "two_context": (2, True),
}


def probes(panel, origins, seed, repeats=3):
    tasks = {}
    for name, (count, context) in TASKS.items():
        sampler = Sampler(panel, seed)
        rows = [(j, *sampler.probe(j, count, context)) for j in origins for _ in range(repeats)]
        tasks[name] = (
            pad([r[1] for r in rows], LENGTH),
            pad([r[2] for r in rows], CONTEXT),
            torch.tensor([r[0] for r in rows]),
        )
    return tasks


def general(panel, origins, seed, repeats=3):
    """Four of an occupation's own rated general skills and nothing else."""
    sampler = Sampler(panel, seed)
    rows = [
        (j, sampler.pick(sampler.rows[j]["Skill"], 4))
        for j in origins
        for _ in range(repeats)
        if len(sampler.rows[j]["Skill"]) >= 4
    ]
    return (
        pad([skills for _, skills in rows], LENGTH),
        pad([[] for _ in rows], CONTEXT),
        torch.tensor([j for j, _ in rows]),
    )
