"""Evidence tests use reviewed synthetic catalogue fixtures, not benchmark claims."""

import json

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.schemas.evidence import EvidenceRequest
from backend.app.services.evidence_corpus import (
    EvidenceUnavailable,
    corpus,
    ingest,
    occupation_passages,
    read_corpus,
)
from backend.app.services.retrieval import build_index, client_for, open_index, retrieve
from backend.tests.test_careers import publish, records  # noqa: F401


@pytest.fixture
def snapshot(tmp_path, records):  # noqa: F811
    root = tmp_path / "catalogue"
    publish(root, records)
    return CatalogueRepository(root).snapshot()


@pytest.fixture
def client(tmp_path, snapshot):
    settings = Settings(
        _env_file=None, catalogue_path=snapshot.path.parent.parent, chroma_path=tmp_path / "chroma"
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_corpus_provenance_and_determinism(tmp_path, snapshot):
    rows, _, metadata = corpus(snapshot)
    assert len({p.evidence_id for p in rows}) == len(rows)
    assert {p.occupation_id for p in rows} == set(snapshot.offsets)
    for passage in rows:
        assert passage.references
        if passage.topic == "software":
            examples = snapshot.detail(passage.occupation_id).software_skills
            assert all(
                any(
                    r.source_file == s.source_file
                    and r.source_row == s.source_row
                    and r.element_id == s.element_id
                    and s.workplace_example in passage.excerpt
                    for s in examples
                )
                for r in passage.references
            )
            continue
        facts = snapshot.facts[passage.occupation_id]
        for ref in passage.references:
            assert any(
                f.source_field == ref.source_field
                and f.source_row == ref.source_row
                and f.value == ref.value
                for f in facts
            )
    assert ingest(snapshot, tmp_path / "evidence") == metadata
    assert ingest(snapshot, tmp_path / "evidence") == metadata
    assert read_corpus(snapshot, tmp_path / "evidence")[0] == rows


def test_corrupted_corpus_rejected(tmp_path, snapshot):
    root = tmp_path / "evidence"
    ingest(snapshot, root)
    next(root.glob("*/passages.jsonl")).write_text("not valid", encoding="utf-8")
    with pytest.raises(EvidenceUnavailable):
        read_corpus(snapshot, root)


def test_absent_index_and_unknown_career(client, snapshot):
    occupation = next(iter(snapshot.offsets))
    response = client.post(f"/careers/{occupation}/evidence", json={})
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "evidence_unavailable"
    assert response.headers["cache-control"] == "no-store"
    assert client.post("/careers/00-0000.00/evidence", json={}).status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"topic": "license"},
        {"limit": 7},
        {"limit": True},
        {"query": "x" * 121},
        {"query": " "},
        {"profile": {}},
    ],
)
def test_evidence_contract(client, snapshot, payload):
    occupation = next(iter(snapshot.offsets))
    assert client.post(f"/careers/{occupation}/evidence", json=payload).status_code == 422


class FixtureEncoder:
    """Stable orthogonal unit vectors for plumbing only, never production embeddings."""

    def encode(self, texts, **kwargs):
        import numpy as np

        matrix = np.zeros((len(texts), 384), dtype=np.float32)
        for i, text in enumerate(texts):
            matrix[i, 1 if text == "unrelated topic" else 0] = 1
        return matrix


@pytest.fixture
def indexed(tmp_path, snapshot):
    pytest.importorskip("chromadb")
    pytest.importorskip("numpy")
    root = tmp_path / "chroma"
    corpus_root = tmp_path / "evidence"
    ingest(snapshot, corpus_root)
    build_index(snapshot, corpus_root, root, FixtureEncoder())
    return root, corpus_root


def test_chroma_roundtrip_scoped_and_abstains(snapshot, indexed):
    root, _ = indexed
    for code in snapshot.offsets:
        outcome = retrieve(snapshot, root, code, EvidenceRequest(), FixtureEncoder())
        assert outcome.status == "ready"
        assert outcome.persisted is False
        assert outcome.passages
        allowed = {p.evidence_id for p in occupation_passages(snapshot, code)}
        assert all(
            p.occupation_id == code and p.topic == "overview" and p.evidence_id in allowed
            for p in outcome.passages
        )
        assert all(p.similarity == pytest.approx(1.0) for p in outcome.passages)
        missing = retrieve(
            snapshot, root, code, EvidenceRequest(query="unrelated topic"), FixtureEncoder()
        )
        assert missing.status == "insufficient_evidence"
        assert not missing.passages


def test_route_real_collection(client, snapshot, indexed, monkeypatch):
    import backend.app.services.retrieval as retrieval

    monkeypatch.setattr(retrieval, "local_encoder", FixtureEncoder)
    code = next(iter(snapshot.offsets))
    response = client.post(f"/careers/{code}/evidence", json={"limit": 1})
    assert response.status_code == 200
    assert response.json()["passages"][0]["occupation_id"] == code
    assert response.json()["source"]["license_url"]
    assert len(response.json()["passages"]) == 1


def test_tampered_document_rejected(snapshot, indexed):
    root, _ = indexed
    collection, _ = open_index(snapshot, root)
    code = next(iter(snapshot.offsets))
    original = next(p for p in occupation_passages(snapshot, code) if p.topic == "overview")
    collection.update(
        ids=[original.evidence_id],
        documents=["not in the catalogue"],
        embeddings=FixtureEncoder().encode(["text"]).tolist(),
    )
    with pytest.raises(EvidenceUnavailable, match="inconsistent"):
        retrieve(snapshot, root, code, EvidenceRequest(), FixtureEncoder())


def test_incompatible_index_rejected(snapshot, indexed):
    root, _ = indexed
    pointer = root / "CURRENT.json"
    raw = json.loads(pointer.read_text(encoding="utf-8"))
    raw["metadata"]["catalogue_generation"] = "x"
    pointer.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(EvidenceUnavailable):
        open_index(snapshot, root)


def test_failed_refresh_preserves_pointer(snapshot, indexed):
    root, corpus_root = indexed
    before = (root / "CURRENT.json").read_bytes()

    class BrokenEncoder:
        def encode(self, *args, **kwargs):
            raise RuntimeError("broken")

    from backend.app.services.embeddings import EmbeddingsUnavailable

    with pytest.raises(EmbeddingsUnavailable):
        build_index(snapshot, corpus_root, root, BrokenEncoder())
    assert (root / "CURRENT.json").read_bytes() == before


class WordEncoder:
    """Bag-of-words vectors, so that a bundle of facts dilutes a single name."""

    def __init__(self):
        self.words = {}

    def encode(self, texts, **kwargs):
        import re

        import numpy as np

        matrix = np.zeros((len(texts), 384), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in re.findall(r"[a-z]+", text.lower()):
                matrix[i, self.words.setdefault(word, len(self.words))] += 1
        return matrix / np.linalg.norm(matrix, axis=1, keepdims=True)


def test_named_statement_survives_a_bundled_passage(tmp_path, records):  # noqa: F811
    """Six tools share one passage. Its vector alone falls below the threshold."""
    pytest.importorskip("chromadb")
    from backend.app.services.retrieval import MIN_SIMILARITY, embedding_text

    tool = records[0]["software_skills"][0]
    names = ["Zebra", *(f"Fixture{x} suite {x} tool {x} pack {x}" for x in "bcdef")]
    records[0]["software_skills"] = [
        dict(tool, workplace_example=name, source_row=i) for i, name in enumerate(names, 2)
    ]
    publish(tmp_path / "catalogue", records)
    snapshot = CatalogueRepository(tmp_path / "catalogue").snapshot()
    ingest(snapshot, tmp_path / "evidence")
    encoder = WordEncoder()
    build_index(snapshot, tmp_path / "evidence", tmp_path / "chroma", encoder)
    code = records[0]["occupation_id"]
    request = EvidenceRequest(topic="software", query="Zebra")
    found = retrieve(snapshot, tmp_path / "chroma", code, request, encoder)
    (passage,) = found.passages
    whole, query = encoder.encode([embedding_text(passage), "Zebra"])
    assert whole @ query < MIN_SIMILARITY
    assert passage.highlight == "Zebra" and passage.similarity == pytest.approx(1)
    assert passage.retrieval == "vector" and "Zebra" in passage.excerpt
    browse = retrieve(
        snapshot, tmp_path / "chroma", code, EvidenceRequest(topic="software"), encoder
    )
    assert browse.passages and browse.passages[0].highlight is None


def test_source_rows_join_exactly(snapshot):
    from backend.app.services.evidence_corpus import fact_index, passage_facts, source_key

    for code in snapshot.offsets:
        pairs = passage_facts(snapshot, code)
        index = fact_index(pairs)
        for passage, facts in pairs:
            assert passage in occupation_passages(snapshot, code)
            for fact, reference in zip(facts, passage.references, strict=True):
                assert fact.text in passage.excerpt
                # A title and a description share one row. Ranked matches have an element ID.
                if fact.element_id:
                    found, source = index[source_key(reference)]
                    assert found == fact and source.evidence_id == passage.evidence_id


def test_first_requests_share_one_client_and_one_encoder(tmp_path, monkeypatch):
    """Two early requests used to open Chroma at the same moment, and both failed."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    chromadb = pytest.importorskip("chromadb")
    from backend.app.services import embeddings

    active, most, loads = [0], [0], []

    def slow(*_, **__):
        active[0] += 1
        most[0] = max(most[0], active[0])
        time.sleep(0.02)
        active[0] -= 1
        return "client"

    monkeypatch.setattr(chromadb, "PersistentClient", slow)
    monkeypatch.setattr(embeddings, "load_encoder", lambda **_: loads.append(slow()) or "encoder")
    embeddings._encoder.cache_clear()
    try:
        with ThreadPoolExecutor(4) as pool:
            assert set(pool.map(lambda _: client_for(tmp_path), range(4))) == {"client"}
            assert most == [1]
            assert set(pool.map(lambda _: embeddings.local_encoder(), range(4))) == {"encoder"}
        assert len(loads) == 1
    finally:
        embeddings._encoder.cache_clear()
