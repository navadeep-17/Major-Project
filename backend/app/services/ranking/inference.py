"""Rank careers for one student with the frozen CC-SK10 model.

Confirmed answers become concepts, the model scores all 920 occupations, and each result keeps
the source rows behind it. Weights never change here and every file is checked before use.
"""

import json
from functools import lru_cache
from hashlib import sha256

from backend.app.core.config import PROJECT_ROOT
from backend.app.repositories.occupation_facts import label_key
from backend.app.schemas.guidance import (
    Basis,
    GraphReason,
    Question,
    Recommendation,
    Recommendations,
)
from backend.app.services.graph_service import graph_index
from backend.app.services.ranking import ModelUnavailable
from backend.app.services.ranking.present import family, preparation, profile_strength
from backend.app.services.software import identifier, key

ROOT = PROJECT_ROOT / "storage/model"
LOCK = PROJECT_ROOT / "ml/locks/model.json"
SHOWN = 8
ASKED = 4


def checked(path, expected):
    if path.is_symlink() or path.stat().st_size > 16_000_000:
        raise ModelUnavailable
    content = path.read_bytes()
    if sha256(content).hexdigest() != expected:
        raise ModelUnavailable
    return content


@lru_cache(maxsize=1)
def decode(blob, metadata):
    from safetensors.torch import load

    from ml.model import restore

    return restore(load(blob)), json.loads(metadata)


def expected():
    """Published digests, with the checkpoint this computer trained if it has its own."""
    lock = json.loads(LOCK.read_bytes())
    own = ROOT / "local.json"
    if own.exists():
        lock["checkpoint"] = json.loads(own.read_bytes())["checkpoint"]
    return lock


def published(checkpoint):
    return checkpoint == json.loads(LOCK.read_bytes())["checkpoint"]


def bundle(generation):
    try:
        lock = expected()
        model, data = decode(
            checked(ROOT / "model.safetensors", lock["checkpoint"]),
            checked(ROOT / "mapping.json", lock["mapping"]),
        )
        if data["generation"] != generation:
            raise ModelUnavailable
        return model, data, lock["checkpoint"]
    except Exception as exc:
        raise ModelUnavailable from exc


def features(profile, nodes):
    """Map confirmed claims to concepts. Skills and stated interests stay separate."""
    # Knowledge areas share names with skills, so they are reachable only by confirmed key.
    lookup = {
        label_key(n["name"]): i
        for i, n in enumerate(nodes)
        if n["kind"] not in ("Knowledge", "DWA")
    }
    blocked = {key(s.name) for s in profile.skills if s.possession != "has_skill"}
    found = {}
    omitted = []
    for s in profile.skills:
        k = key(s.name)
        i = lookup.get(k)
        if (
            i is None
            or k in blocked
            or nodes[i]["kind"] not in ("Skill", "Software")
            or s.canonical_element_id not in (None, identifier(nodes[i]))
            or (s.source == "resume_self_reported" and not s.canonical_element_id)
        ):
            omitted.append(s.name)
            continue
        found[i] = ("skills", s.name)
    for field, kind in (("interests", "Interest"), ("preferred_activities", "Activity")):
        for text in getattr(profile, field):
            i = lookup.get(label_key(text))
            if i is not None and nodes[i]["kind"] == kind:
                found[i] = (field, text)
            else:
                omitted.append(text)
    return dict(sorted(found.items())), omitted


def reviewed(profile, nodes):
    """Confirmed study areas and activities, addressed by their published key."""
    choices = {}
    omitted = []
    if not profile.contexts:
        return choices, omitted
    keys = {n["uid"]: i for i, n in enumerate(nodes) if n["kind"] in ("Knowledge", "DWA")}
    for item in profile.contexts:
        i = keys.get(item.key)
        if i is None or nodes[i]["name"] != item.name:
            omitted.append(item.name)
            continue
        choices[item.role, i] = item.name
    return choices, omitted


def overlaps(code, graph, nodes, found, shared):
    for i, (field, text) in found.items():
        n = nodes[i]
        for edge in graph.incoming[n["uid"]]:
            if graph.nodes[edge["source_uid"]]["occupation_id"] != code:
                continue
            p = edge["properties"]
            yield GraphReason(
                occupation_id=code,
                input_field=field,
                input_text=text,
                node_uid=n["uid"],
                node_kind=n["kind"],
                node_name=n["name"],
                element_id=n["element_id"],
                relationship=edge["type"],
                source_file=p["source_file"],
                source_row=p["source_row"],
                scale_id=p.get("scale_id"),
                value=p.get("value"),
                date=p.get("date"),
                match="exact",
                similarity=None,
                observation_weight=1,
                contribution=0,
                shared_by=shared[i],
            )
            break


def context_overlaps(code, nodes, choices, shared):
    from backend.app.services.context_graph import TYPES, VERSION
    from backend.app.services.context_search import strengths

    supported = strengths() if choices else {}
    for (role, i), label in choices.items():
        node = nodes[i]
        value, row = supported[node["uid"]].get(code, (0, None))
        if value <= 0:
            continue
        yield GraphReason(
            occupation_id=code,
            input_field=role,
            input_text=label,
            node_uid=VERSION + ":" + node["uid"],
            node_kind=node["kind"],
            node_name=label,
            element_id=node["uid"],
            relationship=TYPES[node["kind"]]
            if node["kind"] == "Knowledge"
            else "PERFORMS_TASK/MAPS_TO_DWA",
            source_file=row["source_file"],
            source_row=row["source_row"],
            scale_id=row.get("scale_id"),
            value=row.get("value"),
            date=row["date"],
            match="exact",
            similarity=None,
            observation_weight=value,
            contribution=0,
            shared_by=shared[i],
        )


def score(model, found, choices):
    """Every candidate score for one student, with the intermediate tensors."""
    import torch

    skills = [i for i, (field, _) in found.items() if field == "skills"]
    stated = [i for i, (field, _) in found.items() if field != "skills"]
    stated += [i for _, i in choices]
    # The same concept confirmed under two roles is one statement, not two votes.
    context = list(dict.fromkeys(stated)) or [-1]
    trace = {}
    with torch.inference_mode():
        scores = model(torch.tensor([skills]), torch.tensor([context]), trace)[0]
    if not scores.isfinite().all():
        raise ModelUnavailable
    return scores, trace


def follow_up(profile, model, nodes, scores, found, choices):
    """What to ask next. Anything the student already answered, in any way, is not asked again."""
    from backend.app.services.ranking.questions import askable, informative

    def address(node):
        return node["uid"] if node["kind"] == "DWA" else identifier(node)

    names = {key(s.name) for s in profile.skills}
    ids = {s.canonical_element_id for s in profile.skills}
    stated = {*found, *(i for _, i in choices)}
    free = askable(nodes, model.observed)
    for i in free.nonzero().flatten().tolist():
        if i in stated or key(nodes[i]["name"]) in names or address(nodes[i]) in ids:
            free[i] = False
    return [
        Question(
            kind="activity" if nodes[i]["kind"] == "DWA" else "skill",
            key=address(nodes[i]),
            name=nodes[i]["name"],
        )
        for i in informative(scores, model.observed, free, ASKED)
    ]


def recommend(profile, state, *, diagnostics=None):
    snap = state.catalogue.snapshot()
    model, data, checkpoint = bundle(snap.generation)
    nodes, codes = data["nodes"], data["codes"]
    found, excluded = features(profile, nodes)
    choices, unmatched = reviewed(profile, nodes)
    excluded += unmatched
    shared = model.observed.sum(1).int().tolist()
    strength = profile_strength(found, choices, shared, len(codes))
    rows = []
    if any(field == "skills" for field, _ in found.values()):
        from backend.app.services.ranking.inspection import decompose, neighbours

        scores, trace = score(model, found, choices)
        graph = graph_index(state.catalogue, snap.generation)
        jobs = {s.occupation_id: s for s in snap.summaries}
        if strength.level in ("sparse", "limited"):
            strength.questions = follow_up(profile, model, nodes, scores, found, choices)
        order = scores.argsort(descending=True, stable=True)[:SHOWN].tolist()
        for rank, j in enumerate(order, 1):
            code = codes[j]
            parts = decompose(model, trace, nodes, found, choices, code, j, scores[j].item())
            if diagnostics is not None:
                parts.links = neighbours(model, trace, nodes, j)
                diagnostics.append(parts)
            try:
                reasons = [
                    *overlaps(code, graph, nodes, found, shared),
                    *context_overlaps(code, nodes, choices, shared),
                ]
                typical = preparation(code)
            except (ValueError, OSError) as exc:
                raise ModelUnavailable from exc
            given = parts.evidence
            rows.append(
                Recommendation(
                    basis=Basis(
                        skills=given["skills"] + given["importance"],
                        context=given["knowledge"] + given["direction"],
                        learned=parts.learned,
                    ),
                    family=family(code),
                    preparation=typical,
                    context_points=given["knowledge"] + given["direction"],
                    rank=rank,
                    occupation=jobs[code],
                    score=scores[j].item(),
                    reasons=reasons,
                )
            )
    return Recommendations(
        generation=snap.generation,
        checkpoint=checkpoint,
        published=published(checkpoint),
        candidates=len(codes),
        encoded=[nodes[i]["name"] for i in found] if rows else [],
        context_used=[f"{role} · {label}" for (role, _), label in choices.items()] if rows else [],
        excluded=excluded,
        profile_strength=strength,
        suggestions=rows,
        source=snap.source,
        attribution=snap.attribution,
    )
