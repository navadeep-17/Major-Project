"""Optional explanation written by Gemini from supplied evidence, then checked on this machine.

The provider receives the career title, the names of matching entries the student confirmed with
the role they gave them, and public O*NET or resource text. It never receives typed text, a
résumé, a score or a rank. A sentence is shown only if sentence_check accepts it.
"""

from dataclasses import dataclass

from backend.app.schemas.evidence import SourceReference
from backend.app.schemas.explanations import NarrativeSentence, NarrativeSource
from backend.app.schemas.learning import PlanRequest
from backend.app.services import gemini
from backend.app.services.learning_plan import build_plan
from backend.app.services.sentence_check import problem

TOPICS = ("skills", "interests", "work", "preparation", "resources")
PLACES = {"overview": "work", "tasks": "work", "next_checks": "preparation"}
# The one other group a sentence may cite besides its own.
ALSO = {"skills": "work", "interests": "work", "resources": "preparation"}
EDUCATION = "education.name"
NOTES = {
    "jobzone.name": "O*NET preparation group, describing US workers",
    EDUCATION: "Education level that US workers in this career reported most often",
}
MAX_SENTENCES = 2


@dataclass(frozen=True)
class Row:
    """One piece of evidence. `text` is copied from its source."""

    id: str
    topic: str
    text: str
    note: str = ""
    # What the student said about this item, such as "study area" or "not mentioned".
    student: str = ""
    # Student rows that the local matcher already tied to this task.
    linked_to: tuple = ()
    # Part of a title or qualification can mean something else, so it is named completely.
    in_full: bool = False
    reference: SourceReference | None = None
    url: str | None = None


def observed(gaps):
    """Compared skills and tools by source row, with O*NET's definition or category."""
    rows = [(r, r.description) for r in gaps.comparisons]
    rows += [(r, r.evidence.category) for r in gaps.technical]
    return {(r.evidence.source_file, r.evidence.source_row): (r, note or "") for r, note in rows}


def evidence_rows(claims, gaps, resources=()):
    """The local claims marked can_send, then resources, numbered within each topic."""
    found = observed(gaps)
    rows = []
    entries = {}
    for claim in claims:
        if not claim.can_send:
            continue
        topic = PLACES.get(claim.section, claim.section)
        source = claim.reference
        linked = [i for name in claim.inputs for i in entries.get(name, [])]
        degree = source.source_field == EDUCATION
        row = Row(
            id=f"{topic}-{1 + sum(r.topic == topic for r in rows)}",
            topic=topic,
            # One qualification carries its long definition after a dash.
            text=claim.quote.partition(" - ")[0] if degree else claim.quote,
            note=NOTES.get(source.source_field)
            or found.get((source.source_file, source.source_row), (None, ""))[1],
            student=claim.student or "",
            linked_to=tuple(dict.fromkeys(linked)) if topic == "work" else (),
            in_full=degree,
            reference=source,
        )
        rows.append(row)
        if topic in ("skills", "interests"):
            for name in claim.inputs:
                entries.setdefault(name, []).append(row.id)
    for i, (resource, taught) in enumerate(resources, 1):
        rows.append(
            Row(
                id=f"resources-{i}",
                topic="resources",
                text=resource.title,
                note=f"Reviewed {resource.kind} from {resource.provider} for {', '.join(taught)}",
                in_full=True,
                url=resource.url,
            )
        )
    return rows


def resources_for(claims, gaps, snapshot, profile):
    """What the learning plan would pick for the open items above, with default preferences."""
    found = observed(gaps)
    keys = [
        (c.reference.source_file, c.reference.source_row)
        for c in claims
        if c.can_send and c.section == "next_checks"
    ]
    goals = [found[key][0].element_id for key in keys if key in found]
    if not goals:
        return []
    request = PlanRequest(profile=profile, objective_ids=goals)
    plan = build_plan(snapshot, gaps.occupation_id, request)
    taught = {}
    for objective in plan.objectives:
        if objective.resource_id:
            taught.setdefault(objective.resource_id, []).append(objective.skill.name)
    return [(s.resource, taught[s.resource.id]) for s in plan.steps if s.resource.id in taught]


def context(career, rows):
    """Everything the provider receives, besides the fixed instruction."""
    groups = {}
    for row in rows:
        values = dict(id=row.id, text=row.text, note=row.note, student=row.student)
        values["linked_to"] = list(row.linked_to)
        groups.setdefault(row.topic, []).append({k: v for k, v in values.items() if v})
    return {"career": career, "evidence": {t: groups[t] for t in TOPICS if t in groups}}


def cited(sentence, rows):
    """The rows behind a sentence, or None if an identifier is unknown or not allowed here."""
    chosen = [rows.get(i) for i in sentence.evidence]
    if None in chosen or len(set(sentence.evidence)) != len(chosen):
        return None
    own = {r.id for r in chosen if r.topic == sentence.topic}
    other = [r for r in chosen if r.topic != sentence.topic]
    if not own or any(r.topic != ALSO.get(sentence.topic) for r in other):
        return None
    # The provider may not invent a tie between a skill and a task.
    if any(r.topic == "work" and not own & set(r.linked_to) for r in other):
        return None
    return chosen


def checked(draft, rows, career):
    """Accepted sentences in topic order, and the one topic that was left out, if any.

    One bad sentence removes its whole topic. The rest is shown only if one topic at most was
    removed, two or more remain, and one of them is about the student's own entries.
    """
    by_id = {r.id: r for r in rows}
    sections = {}
    for sentence in draft.sentences:
        sections.setdefault(sentence.topic, []).append(sentence)
    kept = []
    failed = {}
    for topic in TOPICS:
        sentences = sections.get(topic, [])
        sources = [cited(s, by_id) for s in sentences]
        issues = [
            problem(topic, s.text, found, career) if found else "evidence"
            for s, found in zip(sentences, sources, strict=True)
        ]
        if len(sentences) > MAX_SENTENCES:
            issues.append("shape")
        issue = next(filter(None, issues), None)
        if issue:
            failed[topic] = issue
            continue
        kept += [narrated(s, found) for s, found in zip(sentences, sources, strict=True)]
    remaining = {s.topic for s in kept}
    personal = {"skills", "interests"} & {r.topic for r in rows}
    if len(failed) > 1 or len(remaining) < 2 or personal and not personal & remaining:
        raise gemini.GenerationError("invalid", next(iter(failed.values()), "coverage"))
    return kept, next(iter(failed), None)


def narrated(sentence, rows):
    return NarrativeSentence(
        topic=sentence.topic,
        text=sentence.text,
        sources=[
            NarrativeSource(
                text=r.text, note=r.note, student=r.student, reference=r.reference, url=r.url
            )
            for r in rows
        ],
    )


def synthesize(settings, snapshot, profile, claims, gaps):
    rows = evidence_rows(claims, gaps, resources_for(claims, gaps, snapshot, profile))
    draft = gemini.generate(settings, context(gaps.title, rows))
    return checked(draft, rows, gaps.title)
