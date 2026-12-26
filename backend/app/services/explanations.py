"""Explain a suggestion from cited public facts. All wording is composed on this machine.

Ranked matches are joined to their exact source row. Vector retrieval only adds context, such
as the tasks closest to a student's tools. Gemini is optional. It may choose which evidence
comes first, and it never writes text that reaches the student.
"""

from dataclasses import dataclass

from backend.app.schemas.evidence import RetrievedPassage
from backend.app.schemas.explanations import Claim, Explanation, SummaryLine
from backend.app.services import gemini
from backend.app.services.career_tasks import career_tasks
from backend.app.services.embeddings import EmbeddingsUnavailable
from backend.app.services.evidence_corpus import (
    EvidenceUnavailable,
    fact_index,
    passage_facts,
    reference,
    source_key,
)
from backend.app.services.gap_service import compare_skills
from backend.app.services.ranking.present import most_common
from backend.app.services.retrieval import MIN_SIMILARITY, rank_statements
from backend.app.services.software import key as tool_key

LABELS = {
    "field": "study area",
    "subject": "studied subject",
    "knowledge": "knowledge area",
    "domain": "preferred domain",
    "career": "career goal",
    "learning": "learning goal",
    "interest": "interest",
    "activity": "preferred activity",
}
ALIGNMENT = {
    "interests",
    "preferred_activities",
    "interest",
    "domain",
    "activity",
    "career",
    "learning",
}
LIMITS = {"skills": 8, "interests": 6}
MAX_TASKS = 4
MAX_CHECKS = 3
MAX_OPTIONS = 12
FAMILIES = {
    "career_interest_types": ("OI", "career interest types"),
    "specific_interest_areas": ("OI", "interest areas"),
    "work_activities": ("IM", "work activities"),
}


@dataclass(frozen=True)
class Item:
    """One citable statement and the student's entry it relates to, if any."""

    fact: object
    passage: object
    reason: object = None
    task: object = None
    link: str = ""
    inputs: tuple = ()
    similarity: float | None = None


@dataclass(frozen=True)
class Evidence:
    snapshot: object
    code: str
    pairs: list
    matches: list
    tasks: list
    gaps: object
    standing: dict
    generation: str | None
    without: list


def ranked_reasons(payload, state, snapshot):
    from backend.app.services.ranking.skills import skills_preview

    if payload.generation != snapshot.generation:
        raise gemini.GenerationError("stale")
    result = skills_preview(payload.profile, state)
    for item in result.suggestions:
        if (
            result.generation == payload.generation
            and item.occupation.occupation_id == payload.occupation_id
        ):
            return item.reasons
    raise gemini.GenerationError("stale")


def standings(snapshot, code, pairs):
    """Position of each rated item within its own scale and family, for this career."""
    detail = snapshot.detail(code)
    groups = []
    for family, (scale, label) in FAMILIES.items():
        rows = {
            r.element_id: r.value
            for r in getattr(detail, family) or []
            if r.scale_id == scale and not r.recommend_suppress and not r.not_relevant
        }
        groups.append((label, rows))
    knowledge = {
        f.element_id: f.value for p, facts in pairs if p.topic == "knowledge" for f in facts
    }
    groups.append(("knowledge areas", knowledge))
    return {
        uid: (1 + sum(other > value for other in rows.values()), len(rows), label)
        for label, rows in groups
        for uid, value in rows.items()
    }


def join_reasons(reasons, pairs):
    """Look each ranked match up by its exact source row. Nothing is approximated."""
    index = fact_index(pairs)
    matches = []
    for reason in reasons:
        fact, passage = index.get(source_key(reason), (None, None))
        if fact is not None and fact.text == reason.node_name:
            matches.append(Item(fact, passage, reason, inputs=(reason.input_text,)))
    return matches


def choose_tasks(tasks, matches, rankings):
    """Exact activity links first, then the closest wording, then the leading core tasks."""
    chosen = {}

    def add(task, **info):
        if len(chosen) < MAX_TASKS and task.fact.element_id not in chosen:
            chosen[task.fact.element_id] = Item(task.fact, task.passage, task=task, **info)

    by_id = {t.fact.element_id: t for t in tasks}
    scores = {}
    for ranking in rankings.values():
        for row in ranking:
            uid = row.fact.element_id
            scores[uid] = max(scores.get(uid, -1), row.similarity)
    activities = [m for m in matches if m.reason.node_kind in ("DWA", "Activity")]
    for match in activities:
        uid = match.reason.element_id.removeprefix("DWA:")
        linked = [t for t in tasks if t.performs(uid)]
        linked.sort(key=lambda t: (not t.core, -scores.get(t.fact.element_id, 0)))
        for task in linked[: 2 if len(activities) == 1 else 1]:
            add(task, link=match.fact.text, inputs=match.inputs)
    nearest = {}
    for name, ranking in rankings.items():
        close = [row for row in ranking if row.similarity >= MIN_SIMILARITY]
        # A supplemental task is only shown when no core task is close enough.
        top = min(close, key=lambda r: not by_id[r.fact.element_id].core, default=None)
        if top:
            nearest.setdefault(top.fact.element_id, []).append((top.similarity, name))
    for uid, found in sorted(nearest.items(), key=lambda r: (-len(r[1]), -max(r[1])[0]))[:2]:
        names = tuple(name for _, name in sorted(found, reverse=True))
        add(by_id[uid], inputs=names, similarity=max(found)[0])
    for task in tasks:
        add(task)
    return list(chosen.values())


def evidence_for(payload, state, *, need_index=True):
    """Collect citable facts locally. This never loads provider credentials."""
    snapshot = state.catalogue.snapshot()
    reasons = ranked_reasons(payload, state, snapshot)
    code = payload.occupation_id
    pairs = passage_facts(snapshot, code)
    gaps = compare_skills(snapshot, code, payload.profile)
    priorities = {
        (r.evidence.source_file, r.evidence.source_row): r.priority for r in gaps.technical
    }
    priorities.update(
        {(r.evidence.source_file, r.evidence.source_row): r.priority for r in gaps.comparisons}
    )

    def weight(match):
        reason = match.reason
        found = priorities.get((reason.source_file, reason.source_row))
        if found:
            return ("high", "medium", "low").index(found.level), found.rank
        if reason.node_kind == "Knowledge":
            return 0 if reason.value >= 4 else 1 if reason.value >= 3 else 3, -reason.value
        return 0, -(reason.value or 0)

    matches = sorted(join_reasons(reasons, pairs), key=weight)
    tasks = career_tasks(snapshot, code, pairs)
    words = [m.reason.input_text for m in matches if m.reason.node_kind in ("Skill", "Software")]
    words = list(dict.fromkeys(words))
    generation = None
    rankings = {}
    try:
        names = {m.reason.input_text: m.fact.text for m in matches}
        found, generation = rank_statements(
            snapshot, state.chroma_path, code, "tasks", [names[w] for w in words]
        )
        rankings = dict(zip(words, found, strict=True))
    except (EvidenceUnavailable, EmbeddingsUnavailable):
        if need_index:
            raise
    profile = payload.profile
    supplied = [s.name for s in profile.skills if s.possession == "has_skill"]
    supplied += [*profile.interests, *profile.preferred_activities]
    supplied += [c.name for c in profile.contexts]
    matched = {tool_key(r.input_text) for r in reasons}
    return Evidence(
        snapshot=snapshot,
        code=code,
        pairs=pairs,
        matches=matches,
        tasks=choose_tasks(tasks, matches, rankings),
        gaps=gaps,
        standing=standings(snapshot, code, pairs),
        generation=generation,
        without=[name for name in dict.fromkeys(supplied) if tool_key(name) not in matched],
    )


def ordinal(number):
    suffix = "th" if number % 100 in (11, 12, 13) else {1: "st", 2: "nd", 3: "rd"}.get(number % 10)
    return f"{number}{suffix or 'th'}"


def joined(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def cite(item, text, section, *, kind="reason", quote=None):
    fact = item.fact
    return Claim(
        kind=kind,
        text=text,
        section=section,
        quote=quote or fact.text,
        inputs=list(item.inputs),
        citation=RetrievedPassage(
            **item.passage.model_dump(),
            similarity=1.0 if item.similarity is None else round(item.similarity, 6),
            highlight=fact.text,
            retrieval="source_join" if item.similarity is None else "vector",
        ),
        reference=reference(fact),
    )


def reach(priority, what):
    share = priority.shared_by / priority.careers
    count = f"{priority.shared_by} of {priority.careers} careers"
    if priority.shared_by == 1:
        return "No other career in the catalogue does, so it is very specific to this one."
    if share <= 0.1:
        return f"Only {count} {what}, so it helps set this career apart."
    if share >= 0.6:
        return f"{count} {what}, so it carries over widely but says little about this one."
    return f"{count} {what}."


def skill_text(row, gaps):
    place = 1 + sum(r.evidence.importance > row.evidence.importance for r in gaps.comparisons)
    return (
        f"O*NET rates it {row.evidence.importance:g} out of 5 for importance in this career, "
        f"{ordinal(place)} of {len(gaps.comparisons)} rated skills."
    )


def tool_text(row):
    text = "O*NET lists it among the software used in this career"
    if row.priority.in_demand:
        return text + " and marks it in demand: frequent in US job postings for this career."
    if row.priority.hot_technology:
        return text + " and marks it a hot technology: frequent across all US job postings."
    return text + "."


def match_claim(item, evidence):
    """One sentence on the student's entry, then what the source records about it."""
    reason, fact = item.reason, item.fact
    entry = f"“{reason.input_text}”"
    if reason.input_text != fact.text:
        entry += f" (O*NET: “{fact.text}”)"
    row = next(
        (
            r
            for r in [*evidence.gaps.comparisons, *evidence.gaps.technical]
            if (r.evidence.source_file, r.evidence.source_row)
            == (fact.source_file, fact.source_row)
        ),
        None,
    )
    if reason.node_kind == "Software" and row:
        text = f"You reported {entry}. {tool_text(row)} {reach(row.priority, 'list it')}"
        return cite(item, text, "skills")
    if reason.node_kind == "Skill" and row:
        text = (
            f"You reported {entry}. {skill_text(row, evidence.gaps)} "
            f"{reach(row.priority, 'rate it 3 or higher')}"
        )
        return cite(item, text, "skills")
    label = LABELS.get(reason.input_field)
    opening = f"You chose {entry} as your {label}." if label else f"You chose {entry}."
    section = "skills" if reason.input_field == "skills" else "interests"
    if reason.node_kind == "DWA":
        text = f"{opening} O*NET links this activity to the tasks of this career."
        if reason.shared_by:
            careers = "career has" if reason.shared_by == 1 else "careers have"
            text += f" {reason.shared_by} {careers} that link."
        return cite(item, text, section)
    if fact.value is None:
        return cite(item, f"{opening} O*NET records it for this career.", section)
    top = 7 if fact.scale_id == "OI" else 5
    measure = "as an interest" if fact.scale_id == "OI" else "for importance"
    text = f"{opening} O*NET rates it {fact.value:g} out of {top} {measure} in this career"
    place = evidence.standing.get(fact.element_id)
    text += f", {ordinal(place[0])} of {place[1]} {place[2]}." if place else "."
    if fact.value < 3:
        text += " That is low, so it plays a small part here."
    return cite(item, text, section)


def task_claim(item):
    text = f"{'Core task' if item.task.core else 'Task'}: “{item.fact.text}”"
    if item.link:
        text += f" O*NET links it to “{item.link}”, which you chose."
    elif item.inputs:
        among = "core tasks" if item.task.core else "tasks"
        text += f" Among this career's {among}, its wording is closest to {joined(item.inputs)}."
    return cite(item, text, "tasks")


def preparation_claims(pairs):
    facts = [(f, p) for p, facts in pairs if p.topic == "preparation" for f in facts]
    for fact, passage in facts:
        if fact.source_field == "jobzone.name":
            zone = fact.text.partition(" — ")[2]
            yield cite(
                Item(fact, passage),
                f"O*NET places this career in “{zone}”. This describes US workers as a group. "
                "It does not decide whether you are eligible.",
                "preparation",
                quote=zone,
            )
            break
    education = [(f, p) for f, p in facts if f.source_field == "education.name"]
    typical = most_common([(fact.element_id, fact.value) for fact, _ in education])
    if typical:
        fact, passage = max(education, key=lambda r: r[0].value)
        level = fact.text.partition(" — ")[2]
        yield cite(
            Item(fact, passage),
            f"Asked what education this job requires, US respondents most often said “{level}” "
            f"({fact.value:g}%). Check the rules where you plan to work.",
            "preparation",
            quote=level,
        )


def check_claims(evidence):
    """Important items the student has not reported. An unknown is never called a gap."""
    rows = {r.element_id: r for r in [*evidence.gaps.comparisons, *evidence.gaps.technical]}
    index = {(f.source_file, f.source_row): (f, p) for p, facts in evidence.pairs for f in facts}
    # Keep low-priority answers visible when nothing more important is open.
    order = [rows[uid] for uid in evidence.gaps.suggested_goal_ids]
    order += [r for r in rows.values() if r.status != "has_skill"]
    seen = set()
    count = 0
    for row in order:
        key = row.evidence.source_file, row.evidence.source_row
        if count == MAX_CHECKS or key in seen or key not in index:
            continue
        seen.add(key)
        count += 1
        kind = "unknown"
        ending = "You have not told us about it, so it is an open question and not a gap."
        if row.basis == "conflicting_reports":
            ending = "Your answers about it disagree. Review your profile."
        elif row.status == "does_not_have_skill":
            kind = "reported_absence"
            ending = "You said you do not have it yet. It could be a learning goal."
        elif row.basis == "self_reported" and row.status == "unknown":
            ending = "You said you are not sure about it, so it is an open question and not a gap."
        fact, passage = index[key]
        detail = tool_text(row) if hasattr(row, "sources") else skill_text(row, evidence.gaps)
        inputs = () if row.basis == "unreported" else (row.name,)
        yield cite(
            Item(fact, passage, inputs=inputs),
            f"“{fact.text}”: {detail} {ending}",
            "next_checks",
            kind=kind,
        )


def compose(options, title):
    """Public context for the provider. No profile text, scores or ranks."""
    return {
        "career": title,
        "matches": [
            dict(
                reason_id=i,
                category=item.reason.input_field if item.reason else "occupation",
                quote=item.fact.text,
                citation=item.passage.evidence_id,
            )
            for i, item in enumerate(options)
        ],
    }


def validate_claims(draft, matches, *, contextual=False):
    """Return the chosen positions once every copied field matches its own candidate."""
    seen = []
    for choice in draft.claims:
        i = choice.reason_id
        if i in seen:
            raise gemini.GenerationError("invalid", "duplicate")
        if not 0 <= i < len(matches):
            raise gemini.GenerationError("invalid", "reason_id")
        reason, fact, passage = matches[i]
        if passage is None or choice.citation != passage.evidence_id:
            raise gemini.GenerationError("invalid", "citation")
        if fact is None or choice.quote != fact.text:
            raise gemini.GenerationError("invalid", "quote")
        if reason is None:
            expected = "occupation" if contextual else None
        else:
            expected = "interest" if reason.input_field in ALIGNMENT else "preparation"
        if choice.focus != expected:
            raise gemini.GenerationError("invalid", "focus")
        seen.append(i)
    return seen


def verify(claims, pairs):
    """Recheck finished claims against freshly derived canonical passages."""
    passages = {p.evidence_id: (p, facts) for p, facts in pairs}
    for claim in claims:
        passage, facts = passages.get(claim.citation.evidence_id, (None, ()))
        cited = claim.citation.model_dump(
            include=set(type(passage).model_fields) if passage else set()
        )
        if passage is None or cited != passage.model_dump():
            raise gemini.GenerationError("invalid", "citation")
        source = next(
            (
                f
                for f, cited_row in zip(facts, passage.references, strict=True)
                if cited_row == claim.reference
            ),
            None,
        )
        if (
            source is None
            or claim.quote not in source.text
            or f"“{claim.quote}”" not in claim.text
            or claim.citation.highlight != source.text
        ):
            raise gemini.GenerationError("invalid", "quote")
    return claims


def summarize(claims):
    """Short lines that restate listed claims by position. No new facts."""

    def line(text, rows, names):
        names = list(dict.fromkeys(name.rstrip(".") for name in names))
        return SummaryLine(text=text.format(joined(names)), supported_by=[i for i, _ in rows])

    numbered = list(enumerate(claims))
    shared = [
        (i, c)
        for i, c in numbered
        if c.section in ("skills", "interests")
        and (c.reference.value is None or c.reference.value >= 3)
    ]
    tasks = [(i, c) for i, c in numbered if c.section == "tasks" and c.inputs]
    checks = [(i, c) for i, c in numbered if c.section == "next_checks"]
    lines = []
    if shared:
        names = [name for _, c in shared for name in c.inputs]
        lines.append(line("From your profile, O*NET records {} for this career.", shared, names))
    if tasks:
        names = [name for _, c in tasks for name in c.inputs]
        lines.append(line("Start with the tasks closest to {}.", tasks, names))
    if checks:
        lines.append(line("Next, think about {}.", checks, [c.quote for _, c in checks]))
    return lines


def descriptions(evidence):
    facts = [(f, p) for p, rows in evidence.pairs for f in rows]
    return [Item(f, p) for f, p in facts if f.source_field == "description"][:1]


def build(evidence, chosen=()):
    """Compose every section. Chosen items lead, and nothing else about them changes."""
    sections = {name: [] for name in LIMITS}
    for item in evidence.matches:
        section = match_claim(item, evidence).section
        if len(sections[section]) < LIMITS[section]:
            sections[section].append(item)
    items = [(item, True) for item in chosen]
    items += [
        (item, False)
        for item in [
            *descriptions(evidence),
            *sections["skills"],
            *sections["interests"],
            *evidence.tasks,
        ]
    ]
    result = []
    used = set()
    for item, highlighted in items:
        key = item.fact.source_file, item.fact.source_row, item.fact.source_field, item.inputs
        if key in used:
            continue
        used.add(key)
        if item.reason:
            claim = match_claim(item, evidence)
        elif item.task:
            claim = task_claim(item)
        else:
            claim = cite(item, f"What the job involves: “{item.fact.text}”", "overview")
        claim.highlighted = highlighted
        result.append(claim)
    result.extend(preparation_claims(evidence.pairs))
    result.extend(check_claims(evidence))
    if not any(c.kind == "reason" for c in result):
        raise gemini.GenerationError("insufficient")
    return verify(result, evidence.pairs)


def respond(payload, evidence, claims, mode):
    return Explanation(
        occupation_id=evidence.code,
        generation=payload.generation,
        index_generation=evidence.generation,
        mode=mode,
        claims=claims,
        summary=summarize(claims),
        without_evidence=evidence.without,
        source=evidence.snapshot.source,
        attribution=evidence.snapshot.attribution,
    )


def explain_local(payload, state):
    """Full cited explanation without a provider. Works without the vector index too."""
    evidence = evidence_for(payload, state, need_index=False)
    return respond(payload, evidence, build(evidence), "local")


def options_for(evidence):
    """Candidates for selection: ranked matches, leading tasks, else the description."""
    matches = evidence.matches
    if any(m.reason.node_kind in ("Knowledge", "DWA") for m in matches):
        matches = sorted(matches, key=lambda m: m.reason.node_kind not in ("Knowledge", "DWA"))
    # The link a task has to the student's entries stays here.
    options = matches[: MAX_OPTIONS - len(evidence.tasks)] + evidence.tasks
    return options or descriptions(evidence)


def explain(payload, state):
    settings = state.settings
    if (
        settings.llm_provider != "gemini"
        or not settings.llm_model.strip()
        or not settings.llm_api_key.get_secret_value().strip()
    ):
        raise gemini.GenerationError("unavailable")
    evidence = evidence_for(payload, state)
    options = options_for(evidence)
    if not options:
        raise gemini.GenerationError("insufficient")
    draft = gemini.generate(settings, compose(options, options[0].passage.title))
    candidates = [(o.reason, o.fact, o.passage) for o in options]
    chosen = [options[i] for i in validate_claims(draft, candidates, contextual=True)]
    return respond(payload, evidence, build(evidence, chosen), "gemini")
