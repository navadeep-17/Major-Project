"""Local skill comparison. Never infer student proficiency from occupational ratings."""

from dataclasses import replace
from itertools import zip_longest

from backend.app.repositories.catalogue import CatalogueUnavailable, Snapshot
from backend.app.schemas.gaps import (
    GapAnalysis,
    SkillComparison,
    SkillEvidence,
    SoftwareEvidence,
    TechnicalComparison,
)
from backend.app.schemas.profiles import StudentProfile
from backend.app.services.career_counts import (
    career_counts,
    ranked,
    skill_priority,
    tool_priority,
)
from backend.app.services.graph_service import RELATIONSHIPS, graph_from_snapshot
from backend.app.services.skill_normalizer import reported_mapping

MAX_SUGGESTED = 6
SKILL_EDGES = {RELATIONSHIPS["essential_skills"], RELATIONSHIPS["transferable_skills"]}


def suggest(comparisons, technical):
    """Reported absences first, then unanswered items that matter most. Unknown is no gap."""
    skills = sorted(comparisons, key=lambda r: r.priority.rank)
    tools = sorted(technical, key=lambda r: r.priority.rank)
    absent = [
        row.element_id
        for row in [*skills, *tools]
        if row.status == "does_not_have_skill" and row.priority.level != "low"
    ]
    open_items = [
        [r.element_id for r in rows if r.status == "unknown" and r.priority.level != "low"]
        for rows in (skills, tools)
    ]
    mixed = [uid for pair in zip_longest(*open_items) for uid in pair if uid]
    return [*absent, *mixed][:MAX_SUGGESTED]


def compare_skills(snapshot: Snapshot, occupation_id: str, profile: StudentProfile) -> GapAnalysis:
    # Build only this career's neighborhood, preserving graph IDs and global normalization.
    summary = next(item for item in snapshot.summaries if item.occupation_id == occupation_id)
    try:
        graph = graph_from_snapshot(replace(snapshot, summaries=(summary,)))
        counts = career_counts(snapshot)
    except (OSError, ValueError, KeyError) as exc:
        raise CatalogueUnavailable("catalogue_corrupt") from exc

    from backend.app.services.software import identifier, key, software_match

    tools = {}
    sources = {}
    reports = {}
    unresolved = []
    for skill in profile.skills:
        # The same product can be filed under two categories. One answer covers every listing.
        matches = snapshot.software_concepts.get(key(skill.name), [])
        chosen = skill.canonical_element_id
        if any(chosen in (None, m.element_id) for m in matches) and (
            skill.source != "resume_self_reported" or chosen
        ):
            for tool in matches:
                tools[tool.element_id] = tool.name
                reports.setdefault(tool.element_id, set()).add(skill.possession)
                sources.setdefault(tool.element_id, set()).add(skill.source)
            continue
        candidate = software_match(skill.name, snapshot.software_concepts)
        if candidate and candidate.status == "ambiguous":
            unresolved.append(candidate)
            continue
        mapping = reported_mapping(skill, snapshot.skill_concepts)
        if mapping.status != "exact":
            unresolved.append(mapping)
        else:
            reports.setdefault(mapping.canonical_element_id, set()).add(skill.possession)

    nodes = {node["uid"]: node for node in graph.nodes}
    comparisons = []
    technical = []
    observed = set()
    skill_order = []
    tool_order = []
    for edge in graph.relationships:
        props = edge["properties"]
        if edge["type"] == "USES_SOFTWARE":
            node = nodes[edge["target_uid"]]
            uid = identifier(node)
            if uid in observed:
                continue
            observed.add(uid)
            flags = props.get("in_demand"), props.get("hot_technology")
            tool_order.append(
                (*tool_priority(counts, occupation_id, uid, *flags), node["name"], uid)
            )
            answers = reports.get(uid, set())
            technical.append(
                TechnicalComparison(
                    element_id=uid,
                    name=node["name"],
                    status=next(iter(answers)) if len(answers) == 1 else "unknown",
                    basis="unreported"
                    if not answers
                    else "conflicting_reports"
                    if len(answers) > 1
                    else "self_reported",
                    sources=sorted(sources.get(uid, [])),
                    evidence=SoftwareEvidence(
                        edge_id=edge["uid"],
                        source_file=props["source_file"],
                        source_row=props["source_row"],
                        category_id=node["element_id"],
                        category=node["category"],
                    ),
                )
            )
            continue
        if (
            edge["type"] not in SKILL_EDGES
            or props["scale_id"] != "IM"
            or props["recommend_suppress"]
            or props["not_relevant"]
        ):
            continue
        node = nodes[edge["target_uid"]]
        element_id = node["element_id"]
        # The importer guarantees one importance observation per occupation and skill.
        if element_id in observed or not 1 <= props["value"] <= 5:
            raise CatalogueUnavailable("catalogue_corrupt")
        observed.add(element_id)
        skill_order.append(
            (
                *skill_priority(counts, occupation_id, element_id, props["value"]),
                node["name"],
                element_id,
            )
        )
        answers = reports.get(element_id, set())
        basis = "unreported"
        if answers:
            basis = "self_reported" if len(answers) == 1 else "conflicting_reports"
        comparisons.append(
            SkillComparison(
                element_id=element_id,
                name=node["name"],
                description=node["description"],
                status=next(iter(answers)) if len(answers) == 1 else "unknown",
                basis=basis,
                evidence=SkillEvidence(
                    relationship=edge["type"],
                    edge_id=edge["uid"],
                    source_file=props["source_file"],
                    source_row=props["source_row"],
                    scale_id=props["scale_id"],
                    importance=props["value"],
                    date=props["date"],
                ),
            )
        )
    for rows, order in ((comparisons, skill_order), (technical, tool_order)):
        priorities = ranked(order)
        for row in rows:
            row.priority = priorities[row.element_id]
    comparisons.sort(
        key=lambda row: (-row.evidence.importance, row.name.casefold(), row.element_id)
    )
    names = {concept.element_id: concept.name for concept in snapshot.skill_concepts}
    names.update(tools)
    shown = {key(row.name) for row in technical}
    outside = [names[k] for k in reports if k not in observed and key(names[k]) not in shown]
    return GapAnalysis(
        technical=sorted(technical, key=lambda t: (t.basis == "unreported", t.priority.rank)),
        occupation_id=occupation_id,
        title=summary.title,
        generation=snapshot.generation,
        graph_generation=graph.metadata["graph_generation"],
        source=snapshot.source,
        attribution=snapshot.attribution,
        comparisons=comparisons,
        unresolved=unresolved,
        outside_evidence=list(dict.fromkeys(outside)),
        suggested_goal_ids=suggest(comparisons, technical),
    )
