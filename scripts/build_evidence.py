"""Write the cited O*NET passages and build the local search index over them.

The new index replaces the old one only when it is complete. Nothing is downloaded. Fetch the
encoder first with scripts/fetch_encoder.py.
"""

import json

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services.evidence_corpus import ingest
from backend.app.services.retrieval import build_index


def main():
    settings = get_settings()
    try:
        snapshot = CatalogueRepository(settings.catalogue_path).snapshot()
        passages = ingest(snapshot, settings.evidence_path)
        index = build_index(snapshot, settings.evidence_path, settings.chroma_path)
    except Exception:
        raise SystemExit(
            "Evidence search was not built and any earlier index is unchanged. Check the "
            "catalogue, the encoder, the retrieval extra and free disk space."
        ) from None
    print(json.dumps(dict(passages=passages, index=index), indent=2))


if __name__ == "__main__":
    main()
