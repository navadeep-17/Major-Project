"""Compare the entire local v3 index with regenerated O*NET evidence."""

import numpy as np

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.schemas.evidence import EvidenceRequest
from backend.app.services.evidence_corpus import read_corpus
from backend.app.services.retrieval import open_index, retrieve


def main():
    cfg = get_settings()
    snap = CatalogueRepository(cfg.catalogue_path).snapshot()
    rows, meta = read_corpus(snap, cfg.evidence_path)
    col, generation = open_index(snap, cfg.chroma_path)
    canonical = {p.evidence_id: p for p in rows}
    assert len(canonical) == len(rows) == col.count() == 30782
    assert col.metadata["corpus_sha256"] == meta["corpus_sha256"]
    codes = set()
    for offset in range(0, len(rows), 512):
        batch = col.get(offset=offset, limit=512, include=["documents", "metadatas", "embeddings"])
        vectors = np.asarray(batch["embeddings"])
        assert vectors.shape == (len(batch["ids"]), 384) and np.isfinite(vectors).all()
        assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-4)
        for uid, text, info in zip(
            batch["ids"], batch["documents"], batch["metadatas"], strict=True
        ):
            p = canonical.pop(uid)
            assert p.excerpt == text and info == dict(occupation_id=p.occupation_id, topic=p.topic)
            codes.add(p.occupation_id)
    assert not canonical and codes == set(snap.offsets)
    print(generation, len(rows), len(codes), flush=True)
    for topic, query in [
        ("software", "Python"),
        ("skills", "Programming"),
        ("knowledge", "Computers and Electronics"),
        ("detailed", "Design software applications."),
        ("preparation", "Typical preparation group"),
    ]:
        code = "15-1252.00"
        result = retrieve(
            snap, cfg.chroma_path, code, EvidenceRequest(topic=topic, query=query, limit=6)
        )
        assert result.passages and all(
            p.occupation_id == code and p.topic == topic for p in result.passages
        )
        print(topic, len(result.passages))


if __name__ == "__main__":
    main()
