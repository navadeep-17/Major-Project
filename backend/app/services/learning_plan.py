"""Deterministic planning from a freshly computed skill comparison."""

from math import ceil

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.schemas.learning import Objective, Practice, Roadmap, Step
from backend.app.services import resource_matcher
from backend.app.services.career_tasks import career_tasks
from backend.app.services.evidence_corpus import EvidenceUnavailable, passage_facts, reference
from backend.app.services.gap_service import compare_skills


class InvalidObjective(ValueError):
    pass


LEVELS = {"high": 0, "medium": 1, "low": 2}


def order(skill):
    """Skills the student says they lack come first, then the highest priority for the career."""
    return (
        skill.status != "does_not_have_skill",
        LEVELS[skill.priority.level],
        skill.priority.rank,
        skill.name.casefold(),
        skill.element_id,
    )


def reported(snapshot, profile, available):
    """IDs the student reports having, with tools that this career does not list."""
    from backend.app.services.software import key

    names = {}
    for skill in profile.skills:
        names.setdefault(key(skill.name), set()).add(skill.possession)
    return {s.element_id for s in available if s.status == "has_skill"} | {
        concept.element_id
        for name, answers in names.items()
        if answers == {"has_skill"}
        for concept in snapshot.software_concepts.get(name, [])
    }


def detail(goal):
    return getattr(goal, "description", None) or getattr(goal.evidence, "category", "")


def nearest(snapshot, code, goals, root):
    """Rank the career's tasks by wording for each goal. Only public skill text is used."""
    if root is None:
        return [[] for _ in goals]
    from backend.app.services.embeddings import EmbeddingsUnavailable
    from backend.app.services.retrieval import MIN_SIMILARITY, rank_statements

    queries = [f"{g.name}. {detail(g)}" for g in goals]
    try:
        rankings, _ = rank_statements(snapshot, root, code, "tasks", queries)
    except (EvidenceUnavailable, EmbeddingsUnavailable):
        return [[] for _ in goals]
    return [[row for row in ranking if row.similarity >= MIN_SIMILARITY] for ranking in rankings]


def practices(snapshot, code, goals, root):
    """One step per goal from the career's published tasks. It needs no index and no resource."""
    try:
        pairs = passage_facts(snapshot, code)
        tasks = career_tasks(snapshot, code, pairs)
    except (EvidenceUnavailable, CatalogueUnavailable):
        return {}
    facts = [t.fact for t in tasks] or [
        fact for passage, rows in pairs if passage.topic == "tasks" for fact in rows
    ]
    if not goals or not facts:
        return {}
    core = {t.fact.element_id for t in tasks if t.core}
    used = set()
    result = {}
    for goal, ranking in zip(goals, nearest(snapshot, code, goals, root), strict=True):
        ranking = [r for r in ranking if r.fact.element_id in core] or ranking
        if ranking:
            # Vary the task between goals only when another one is about as close.
            close = [r.fact for r in ranking if r.similarity >= ranking[0].similarity - 0.05]
            fact = next((f for f in close if f.element_id not in used), close[0])
            text = f"Plan or simulate a small version of this task and practise {goal.name} in it."
        else:
            fact = next((f for f in facts if f.element_id not in used), facts[0])
            opening = "one of the tasks O*NET lists for this career"
            if fact.element_id in core:
                opening = "one of the career's core tasks"
            text = (
                f"This is {opening}. O*NET does not link it to "
                f"{goal.name}. Work out where {goal.name} would help, then try that part."
            )
        used.add(fact.element_id)
        result[goal.element_id] = Practice(
            text=text + " Get supervision for equipment, patients or the public.",
            task=fact.text,
            reference=reference(fact),
            basis="closest_wording" if ranking else "leading_task",
        )
    return result


def build_plan(snapshot, code, payload, root=None):
    gaps = compare_skills(snapshot, code, payload.profile)
    available = [*gaps.comparisons, *gaps.technical]
    needs = gaps.learning_need_ids
    chosen = needs if payload.objective_ids is None else payload.objective_ids
    if len(set(chosen)) != len(chosen) or not set(chosen) <= {s.element_id for s in available}:
        raise InvalidObjective()
    preferences = payload.preferences
    resources = {}
    status = "insufficient_information"
    message = "Select at least one skill you want to practice. Unknown skills are not gaps."
    if not available:
        status = "insufficient_evidence"
        message = "No usable occupational skill or software evidence. Try another career."
    elif chosen:
        try:
            resources = resource_matcher.current_catalogue(snapshot)
        except (ValueError, OSError):
            pass
        status = "unavailable"
        message = "No matching verified resources. Review your budget or choose another objective."
        if not resources:
            message = "Resource catalogue unavailable. Ask the operator to verify the catalogue."

    selected = {}
    objectives = []
    now = resource_matcher.utc_now()
    goals = sorted((s for s in available if s.element_id in chosen), key=order)
    practice = practices(snapshot, code, goals, root)
    known = reported(snapshot, payload.profile, available) - set(chosen)
    tools = {s.element_id: s.priority.rank for s in gaps.technical}
    for skill in goals:
        key, chain, issue = resource_matcher.match(
            skill.element_id,
            resources,
            selected,
            preferences,
            now,
            known=known,
            goals=set(chosen),
            tools=tools,
        )
        selected.update((row.id, row) for row in chain)
        objectives.append(
            Objective(
                skill=skill,
                basis="reported_need" if skill.element_id in needs else "student_choice",
                resource_id=key,
                issue=issue,
                practice=practice.get(skill.element_id),
            )
        )
    if chosen and practice and not selected:
        message = (
            "No matching verified resources. Start with the practice steps below. "
            "They come from this career's published tasks."
        )
    steps = []
    hours = 0 if selected else None
    cost = 0 if selected else None
    for row in selected.values():
        before = hours
        hours = hours + row.hours if hours is not None and row.hours is not None else None
        cost = cost + row.cost_inr if cost is not None and row.cost_inr is not None else None
        steps.append(
            Step(
                resource=row,
                prerequisite_for=[r.id for r in selected.values() if row.id in r.requires],
                end_week=ceil(hours / preferences.weekly_hours)
                if hours and preferences.weekly_hours
                else None,
                start_week=int(before / preferences.weekly_hours) + 1
                if hours and preferences.weekly_hours
                else None,
                assumes=[resources[i].title for i in row.requires if i not in selected],
                needs_recheck=resource_matcher.needs_recheck(row, now),
            )
        )
    timing = "unknown"
    if steps:
        status = "ready"
        message = "Check prerequisites first. Activities are practice suggestions."
        if any(o.issue for o in objectives):
            status = "partial"
            message = "Some objectives have no usable resource. Review the reasons below."
            if practice:
                message = "Some goals have no usable resource. Use their practice steps instead."
        if any(s.needs_recheck for s in steps):
            message += " Some pages were last reviewed over 90 days ago. Check that they still fit."
        if preferences.target_weeks and steps[-1].end_week:
            timing = (
                "within_target" if steps[-1].end_week <= preferences.target_weeks else "over_target"
            )
    return Roadmap(
        status=status,
        occupation_id=code,
        title=gaps.title,
        generation=gaps.generation,
        source=gaps.source,
        objectives=objectives,
        steps=steps,
        total_hours=hours,
        total_cost_inr=cost,
        timing=timing,
        message=message,
    )
