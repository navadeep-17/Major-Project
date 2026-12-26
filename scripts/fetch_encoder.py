"""Download the pinned MiniLM encoder once. Skill and subject search by meaning need it."""

from backend.app.services.embeddings import (
    MODEL_ID,
    MODEL_REVISION,
    EmbeddingsUnavailable,
    load_encoder,
)


def main():
    try:
        load_encoder(allow_download=True)
    except EmbeddingsUnavailable:
        raise SystemExit(
            "The encoder could not be loaded. Install the embeddings extra, check the internet "
            "connection and unset HF_HUB_OFFLINE."
        ) from None
    print(f"ready {MODEL_ID} {MODEL_REVISION[:12]}")


if __name__ == "__main__":
    main()
