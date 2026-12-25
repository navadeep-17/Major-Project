"""O*NET task statements for one career, with their exact links to work activities."""

from collections import defaultdict
from dataclasses import dataclass

from backend.app.repositories.occupation_facts import OccupationFact
from backend.app.schemas.evidence import EvidencePassage
from backend.app.services.context_graph import GEN, available, graph
from backend.app.services.evidence_corpus import EvidenceUnavailable, passage_facts


@dataclass(frozen=True)
class CareerTask:
    fact: OccupationFact
    passage: EvidencePassage
    core: bool
    activities: frozenset  # Detailed work activity IDs, without the kind prefix.

    def performs(self, element_id):
        """A detailed activity ID nests under its general work activity ID."""
        return any(a == element_id or a.startswith(element_id + ".") for a in self.activities)


def career_tasks(snapshot, code, pairs=None):
    """Core tasks first, otherwise in source order.

    O*NET lists a career's tasks by falling importance. In release 31.0 that held for 96% of
    neighbouring pairs in Task Ratings.txt, so source order is a fair default.
    """
    if snapshot.generation != GEN:
        return []
    try:
        rows = [r for r in graph()["rows"][code] if available(r)]
    except (OSError, ValueError, KeyError) as exc:
        raise EvidenceUnavailable("Context pack missing or corrupted") from exc
    links = defaultdict(set)
    kinds = {}
    for row in rows:
        kind, _, key = row["key"].partition(":")
        if kind == "DWA":
            links[row["task_id"]].add(key)
        elif kind == "Task":
            kinds[row["key"]] = row["task_type"] == "Core"
    pairs = passage_facts(snapshot, code) if pairs is None else pairs
    tasks = [
        CareerTask(
            fact,
            passage,
            kinds.get(fact.element_id, False),
            frozenset(links[fact.element_id.partition(":")[2]]),
        )
        for passage, facts in pairs
        if passage.topic == "tasks"
        for fact in facts
    ]
    return sorted(tasks, key=lambda t: not t.core)
