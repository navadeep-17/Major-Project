"""Explicit local lookup. No profile write, possession inference or query cache."""

from functools import lru_cache
from threading import Lock

from backend.app.repositories.occupation_facts import label_key
from backend.app.schemas.skills import SkillCandidate, SkillMapping, SkillNormalizationResponse
from backend.app.services.career_counts import career_counts
from backend.app.services.embeddings import EmbeddingsUnavailable, encode, local_encoder
from backend.app.services.ranking import ModelUnavailable
from backend.app.services.ranking.inference import bundle
from backend.app.services.resume_parser import NEGATION
from backend.app.services.software import identifier, key, software_match

_lock = Lock()
SHOWN = 5
# Leave room for matches by meaning. "coding" should still reach Programming.
TYPED = 3
# Product names are short and arbitrary, so nonsense reaches .61 against them. Skills are words.
FLOOR = {"Skill": 0.55, "Software": 0.62}


def describe(node):
    return dict(
        element_id=identifier(node),
        name=node["name"],
        description=node.get("category") or node.get("description"),
    )


def comparison_only(concept):
    """A tool in the catalogue that the trained ranker does not have."""
    return dict(
        element_id=concept.element_id,
        name=concept.name,
        description=concept.description,
        used_in_ranking=False,
    )


_names = {}


def names(snapshot):
    """Lookup keys, the name first and then each word, with the careers that list it."""
    if snapshot.generation not in _names:
        model, data, _ = bundle(snapshot.generation)
        listed = model.observed.sum(1).int().tolist()
        rows = [
            (key(n["name"]), listed[i], describe(n))
            for i, n in enumerate(data["nodes"])
            if n["kind"] in FLOOR
        ]
        known = {row[0] for row in rows}
        extra = [found for name, found in snapshot.software_concepts.items() if name not in known]
        counts = career_counts(snapshot).listed if extra else {}
        rows += [
            (
                key(found[0].name),
                max(counts.get(("", c.element_id), 0) for c in found),
                comparison_only(found[0]),
            )
            for found in extra
        ]
        _names.clear()
        _names[snapshot.generation] = [(name, name.split(), n, row) for name, n, row in rows]
    return _names[snapshot.generation]


def completions(text, snapshot):
    """Names a student may be part-way through typing, most widely listed first."""
    typed = key(text)
    if len(typed) < 2:
        return []
    found = [
        (-listed, name, row)
        for name, words, listed, row in names(snapshot)
        if name.startswith(typed) or (len(typed) > 2 and any(w.startswith(typed) for w in words))
    ]
    return [row[2] for row in sorted(found, key=lambda row: row[:2])[:TYPED]]


@lru_cache(maxsize=1)
def vectors(generation, checkpoint):
    _, data, actual = bundle(generation)
    if checkpoint != actual:
        raise EmbeddingsUnavailable()
    return encode(
        local_encoder(), [n["name"] for n in data["nodes"] if n["kind"] in ("Software", "Skill")]
    )


def similar(text, nodes, generation, checkpoint, choices):
    """Names close in meaning. Typed completions still work without the local encoder."""
    try:
        with _lock:
            scores = vectors(generation, checkpoint) @ encode(local_encoder(), [text])[0]
    except EmbeddingsUnavailable:
        if choices:
            return []
        raise
    shown = {c.element_id for c in choices}
    near = [
        nodes[i] for i in (-scores).argsort(kind="stable")[:SHOWN] if close(nodes[i], scores[i])
    ]
    return [n for n in near if identifier(n) not in shown][: SHOWN - len(choices)]


def close(node, score):
    return score >= FLOOR[node["kind"]]


def review(text, snapshot):
    _, data, checkpoint = bundle(snapshot.generation)
    nodes = [n for n in data["nodes"] if n["kind"] in ("Software", "Skill")]
    supported = {identifier(n): n for n in nodes}
    choices = []

    def add(row, method):
        choices.append(SkillCandidate(**row, match=method))

    if not NEGATION.search(text):
        match = software_match(text, snapshot.software_concepts)
        if match:
            for c in match.candidates:
                known = supported.get(c.element_id)
                add(
                    describe(known) if known else comparison_only(c),
                    "exact_name" if label_key(text) == label_key(c.name) else "reviewed_alias",
                )
        else:
            for n in nodes:
                if label_key(n["name"]) == key(text):
                    add(describe(n), "exact_name")
            if not choices:
                for row in completions(text, snapshot):
                    add(row, "completion")
                if len(text) >= 3:
                    for n in similar(text, nodes, snapshot.generation, checkpoint, choices):
                        add(describe(n), "semantic")
    return respond(text, choices, snapshot)


def mark_unranked(mappings, snapshot):
    """Say which suggested tools only comparisons know. Nothing changes without the model."""
    try:
        _, data, _ = bundle(snapshot.generation)
    except ModelUnavailable:
        return
    ranked = {identifier(n) for n in data["nodes"] if n["kind"] in FLOOR}
    for mapping in mappings:
        for c in mapping.candidates:
            c.used_in_ranking = c.element_id in ranked


def respond(text, choices, snapshot):
    certain = [c for c in choices if c.match in ("exact_name", "reviewed_alias")]
    ambiguous = len(certain) > 1
    mapping = SkillMapping(
        input=text,
        status="ambiguous" if ambiguous else "candidates" if choices else "unmapped",
        candidates=choices,
    )
    return SkillNormalizationResponse(
        method="confirmed-concept-review-v1",
        generation=snapshot.generation,
        source=snapshot.source,
        attribution=snapshot.attribution,
        mappings=[mapping],
    )
