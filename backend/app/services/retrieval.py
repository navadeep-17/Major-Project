"""Local Chroma retrieval; only canonical source passages can leave the service."""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from uuid import uuid4

from backend.app.repositories.occupation_facts import OccupationFact
from backend.app.schemas.evidence import EvidencePassage, EvidenceResponse, RetrievedPassage
from backend.app.services.context_graph import GEN
from backend.app.services.embeddings import (
    DIMENSION,
    MODEL_ID,
    MODEL_REVISION,
    encode,
    local_encoder,
)
from backend.app.services.evidence_corpus import (
    EvidenceUnavailable,
    atomic_write,
    canonical,
    digest,
    passage_facts,
    read_corpus,
)

INDEX_SCHEMA = "chroma-occupational-evidence-v3"
# Applied to the best statement in a passage. Set on 100 public occupations by name and task
# lookups against off-topic queries. It is not a validated relevance guarantee.
MIN_SIMILARITY = 0.35
SHORTLIST = 8
BROWSE = {
    "knowledge": "occupational knowledge areas",
    "tasks": "occupational tasks and duties",
    "detailed": "detailed work activities",
    "preparation": "typical preparation and education observations",
    "overview": "occupation description and work duties",
    "skills": "skills relevant to the occupation",
    "interests": "career interests and preferences",
    "activities": "work activities and tasks",
    "software": "software and technology",
}


def embedding_text(passage):
    # Keep excerpts unchanged for citation; MiniLM applies its own token limit.
    return f"{passage.title}: {passage.topic}. {passage.excerpt}"


_opening = Lock()


def client_for(root):
    import chromadb
    from chromadb.config import Settings

    # Chroma shares one system per path and registers it before it is ready to use.
    with _opening:
        return chromadb.PersistentClient(
            path=str(Path(root) / "db"), settings=Settings(anonymized_telemetry=False)
        )


def build_index(snapshot, corpus_root, root, encoder=None):
    rows, corpus_meta = read_corpus(snapshot, corpus_root)
    encoder = encoder if encoder is not None else local_encoder()
    root = Path(root) / ("v3" if snapshot.generation == GEN else "")
    root.mkdir(parents=True, exist_ok=True)
    metadata = {
        "schema": INDEX_SCHEMA,
        "catalogue_generation": snapshot.generation,
        "corpus_sha256": corpus_meta["corpus_sha256"],
        "rows": len(rows),
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "dimension": DIMENSION,
        "distance": "cosine",
    }
    generation = digest(canonical(metadata))
    client = client_for(root)
    # Build isolated collection; publish pointer only after all adds complete.
    name = "evidence-" + uuid4().hex
    collection = client.create_collection(
        name,
        embedding_function=None,
        metadata=metadata,
        configuration={"hnsw": {"space": "cosine"}},
    )
    try:
        for start in range(0, len(rows), 128):
            batch = rows[start : start + 128]
            vectors = encode(encoder, [embedding_text(p) for p in batch])
            collection.add(
                ids=[p.evidence_id for p in batch],
                embeddings=vectors.tolist(),
                documents=[p.excerpt for p in batch],
                metadatas=[{"occupation_id": p.occupation_id, "topic": p.topic} for p in batch],
            )
        if collection.count() != len(rows):
            raise EvidenceUnavailable("Incomplete evidence collection")
        atomic_write(
            root / "CURRENT.json",
            canonical(
                {
                    "generation": generation,
                    "collection": name,
                    "metadata": metadata,
                }
            ),
        )
    except Exception:
        # No published pointer changes; discard failed staging collection.
        client.delete_collection(name)
        raise
    return metadata


def open_index(snapshot, root):
    root = Path(root) / ("v3" if snapshot.generation == GEN else "")
    try:
        pointer = json.loads((root / "CURRENT.json").read_bytes())
        metadata = pointer["metadata"]
        name = pointer["collection"]
        if (
            not re.fullmatch(r"evidence-[a-f0-9]{32}", name)
            or pointer["generation"] != digest(canonical(metadata))
            or metadata["schema"] != INDEX_SCHEMA
            or metadata["catalogue_generation"] != snapshot.generation
            or metadata["model_id"] != MODEL_ID
            or metadata["model_revision"] != MODEL_REVISION
            or metadata["dimension"] != DIMENSION
            or metadata["distance"] != "cosine"
            or not isinstance(metadata["rows"], int)
            or metadata["rows"] < 1
            or not (root / "db" / "chroma.sqlite3").is_file()
        ):
            raise EvidenceUnavailable("Incompatible evidence index")
        collection = client_for(root).get_collection(name, embedding_function=None)
        if collection.metadata != metadata or collection.count() != metadata["rows"]:
            raise EvidenceUnavailable("Incomplete or incompatible evidence index")
        return collection, pointer["generation"]
    except EvidenceUnavailable:
        raise
    except Exception as exc:
        raise EvidenceUnavailable("Evidence index is unavailable; rebuild locally") from exc


def stored_vectors(collection, passages):
    """Read a career's own vectors by ID. Exact scan is faster than filtered ANN here."""
    import numpy as np

    stored = collection.get(
        ids=[p.evidence_id for p in passages], include=["documents", "embeddings"]
    )
    rows = dict(
        zip(
            stored["ids"],
            zip(stored["documents"], stored["embeddings"], strict=True),
            strict=True,
        )
    )
    if set(rows) != {p.evidence_id for p in passages} or any(
        rows[p.evidence_id][0] != p.excerpt for p in passages
    ):
        raise EvidenceUnavailable("Evidence index returned inconsistent source data")
    matrix = np.asarray([rows[p.evidence_id][1] for p in passages], dtype=np.float32)
    if (
        matrix.shape != (len(passages), DIMENSION)
        or not np.isfinite(matrix).all()
        or not np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-4)
    ):
        raise EvidenceUnavailable("Evidence index returned inconsistent source data")
    return matrix


@lru_cache(maxsize=512)
def public_vectors(texts):
    """Vectors of public source statements. Never pass student input, which must not persist."""
    vectors = encode(local_encoder(), list(texts))
    vectors.flags.writeable = False
    return vectors


@dataclass(frozen=True)
class Statement:
    """One source fact scored against one query, with the passage that cites it."""

    passage: EvidencePassage
    fact: OccupationFact
    similarity: float
    passage_similarity: float


def rank_statements(snapshot, root, occupation_id, topic, queries, encoder=None):
    """Shortlist whole passages in the index, then score their individual statements.

    A passage bundles up to six facts, which dilutes its vector. An exact name could fall
    below the threshold. Returns one ranking per query and the index generation.
    """
    collection, generation = open_index(snapshot, root)
    pairs = [(p, facts) for p, facts in passage_facts(snapshot, occupation_id) if p.topic == topic]
    if not pairs or not queries:
        return [[] for _ in queries], generation
    try:
        matrix = stored_vectors(collection, [p for p, _ in pairs])
        # Query text stays on this machine and is not stored in Chroma.
        wanted = encode(encoder or local_encoder(), list(queries)).T
        whole = matrix @ wanted
        shortlists = [(-column).argsort(kind="stable")[:SHORTLIST].tolist() for column in whole.T]
        used = sorted({i for row in shortlists for i in row})
        statements = [(i, fact) for i in used for fact in pairs[i][1]]
        texts = tuple(fact.text for _, fact in statements)
        parts = (encode(encoder, list(texts)) if encoder else public_vectors(texts)) @ wanted
    except EvidenceUnavailable:
        raise
    except Exception as exc:
        raise EvidenceUnavailable("Evidence retrieval failed") from exc

    def cosine(value):
        return max(-1.0, min(1.0, float(value)))

    rankings = []
    for q, shortlist in enumerate(shortlists):
        rows = [
            Statement(pairs[i][0], fact, cosine(part[q]), cosine(whole[i, q]))
            for (i, fact), part in zip(statements, parts, strict=True)
            if i in shortlist
        ]
        # Python's stable sort keeps source order for equal scores.
        rankings.append(sorted(rows, key=lambda r: -r.similarity))
    return rankings, generation


def retrieve(snapshot, root, occupation_id, request, encoder=None):
    text = request.query or BROWSE[request.topic]
    (ranking,), generation = rank_statements(
        snapshot, root, occupation_id, request.topic, [text], encoder
    )
    best = {}
    for row in ranking:
        best.setdefault(row.passage.evidence_id, row)
    passages = [
        RetrievedPassage(
            **row.passage.model_dump(),
            similarity=round(max(row.similarity, row.passage_similarity), 6),
            highlight=row.fact.text if request.query else None,
        )
        for row in best.values()
    ]
    passages.sort(key=lambda p: (-p.similarity, p.evidence_id))
    # A topic-only request deliberately browses the chosen source family.
    passages = [p for p in passages if request.query is None or p.similarity >= MIN_SIMILARITY][
        : request.limit
    ]
    return EvidenceResponse(
        status="ready" if passages else "insufficient_evidence",
        occupation_id=occupation_id,
        index_generation=generation,
        catalogue_generation=snapshot.generation,
        source=snapshot.source,
        attribution=snapshot.attribution,
        passages=passages,
        message=(
            "Retrieved source extracts for exploration, not required qualifications "
            "or assessed skill gaps."
            if passages
            else "No supported passage was retrieved for this topic. Try another topic or query."
        ),
    )
