"""Build and publish the optional local Chroma index. MiniLM is downloaded only on request."""

import argparse
import json

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services.embeddings import load_encoder
from backend.app.services.retrieval import build_index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-download", action="store_true", help="Fetch the pinned encoder")
    if parser.parse_args().allow_download:
        load_encoder(allow_download=True)
    settings = get_settings()
    try:
        snapshot = CatalogueRepository(settings.catalogue_path).snapshot()
        print(
            json.dumps(
                build_index(snapshot, settings.evidence_path, settings.chroma_path), indent=2
            )
        )
    except Exception:
        raise SystemExit(
            "Index build failed; check corpus, local encoder, Chroma extras and storage."
        ) from None


if __name__ == "__main__":
    main()
