"""Ingest only verified, reuse-reviewed O*NET occupational facts."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from backend.app.schemas.evidence import EvidencePassage, SourceReference
from backend.app.services.context_graph import GEN

SCHEMA = "onet-evidence-corpus-v3"
TOPICS = {
    "knowledge": "knowledge",
    "task": "tasks",
    "dwa": "detailed",
    "jobzone": "preparation",
    "education": "preparation",
    "title": "overview",
    "description": "overview",
    "career_interest_types": "interests",
    "specific_interest_areas": "interests",
    "essential_skills": "skills",
    "transferable_skills": "skills",
    "software_skills": "software",
    "work_activities": "activities",
}
CHUNK_SIZE = 6


class EvidenceUnavailable(Exception):
    """An absent, stale, corrupt or unavailable evidence resource."""


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        stream.write(data)
        temp = Path(stream.name)
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def public_facts(snapshot, code):
    from backend.app.repositories.occupation_facts import OccupationFact
    from backend.app.services.context_graph import facts

    yield from snapshot.facts[code]
    try:
        yield from facts(snapshot, code)
    except (OSError, ValueError) as exc:
        raise EvidenceUnavailable("Context pack missing or corrupted") from exc
    for row in snapshot.detail(code).software_skills or []:
        yield OccupationFact(
            row.workplace_example,
            "software_skills.workplace_example",
            row.source_file,
            row.source_row,
            row.element_id,
            None,
            None,
            None,
            0,
            frozenset(),
        )


def occupation_passages(snapshot, occupation_id):
    return [passage for passage, _ in passage_facts(snapshot, occupation_id)]


def passage_facts(snapshot, occupation_id):
    """Every canonical passage with the exact facts it quotes, in reference order."""
    summary = next(item for item in snapshot.summaries if item.occupation_id == occupation_id)
    groups = {}
    for fact in public_facts(snapshot, occupation_id):
        family = fact.source_field.split(".")[0]
        if family in TOPICS:
            groups.setdefault(family, []).append(fact)
    result = []
    for family, facts in sorted(groups.items()):
        # Never merge incompatible scales or different source families.
        for start in range(0, len(facts), CHUNK_SIZE):
            chunk = facts[start : start + CHUNK_SIZE]
            references = [reference(f) for f in chunk]
            # Name observations are filtered by the existing public source policy.
            # Descriptions are exact source text; no additional suitability claim is generated.
            excerpt = "; ".join(f.text for f in chunk)
            payload = dict(
                occupation_id=occupation_id,
                title=summary.title,
                topic=TOPICS[family],
                excerpt=excerpt,
                references=[r.model_dump(mode="json") for r in references],
            )
            identity = digest(canonical([SCHEMA, snapshot.generation, payload]))
            passage = EvidencePassage.model_validate(dict(evidence_id=identity, **payload))
            result.append((passage, tuple(chunk)))
    return result


def reference(fact):
    return SourceReference(
        source_file=fact.source_file,
        source_field=fact.source_field,
        source_row=fact.source_row,
        element_id=fact.element_id,
        scale_id=fact.scale_id,
        value=fact.value,
        date=fact.date,
    )


def source_key(row):
    """Identity of one source observation, shared by ranked reasons and public facts."""
    return row.source_file, row.source_row, row.element_id, row.scale_id, row.value, row.date


def fact_index(pairs):
    """Exact join from a source observation to its fact and canonical passage."""
    return {source_key(fact): (fact, passage) for passage, facts in pairs for fact in facts}


def corpus(snapshot):
    rows = [p for code in sorted(snapshot.offsets) for p in occupation_passages(snapshot, code)]
    if not rows:
        raise EvidenceUnavailable("No reviewed occupational evidence available")
    payload = b"".join(canonical(row.model_dump(mode="json")) + b"\n" for row in rows)
    metadata = {
        "schema": SCHEMA,
        "catalogue_generation": snapshot.generation,
        "rows": len(rows),
        "corpus_sha256": digest(payload),
        "source": snapshot.source.model_dump(mode="json"),
        "attribution": snapshot.attribution,
    }
    return rows, payload, metadata


def ingest(snapshot, root):
    _, payload, metadata = corpus(snapshot)
    root = Path(root) / ("v3" if snapshot.generation == GEN else "")
    generation = digest(canonical(metadata))
    folder = root / generation
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write(folder / "passages.jsonl", payload)
    atomic_write(folder / "manifest.json", canonical(metadata))
    atomic_write(root / "CURRENT.json", canonical({"generation": generation}))
    return metadata


def read_corpus(snapshot, root):
    # Reconstruct canonical content from the verified source; don't trust arbitrary documents.
    rows, expected_payload, expected = corpus(snapshot)
    generation = digest(canonical(expected))
    root = (Path(root) / ("v3" if snapshot.generation == GEN else "")).resolve()
    try:
        pointer = json.loads((root / "CURRENT.json").read_bytes())
        folder = (root / generation).resolve()
        if (
            pointer != {"generation": generation}
            or folder.parent != root
            or (folder / "manifest.json").read_bytes() != canonical(expected)
            or (folder / "passages.jsonl").read_bytes() != expected_payload
        ):
            raise EvidenceUnavailable("Evidence corpus stale or corrupted; re-ingest")
    except (OSError, ValueError, TypeError) as exc:
        raise EvidenceUnavailable("Evidence corpus missing or corrupted; re-ingest") from exc
    return rows, expected
