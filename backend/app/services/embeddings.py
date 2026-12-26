"""The pinned local MiniLM encoder. The application never downloads it."""

from functools import lru_cache
from threading import Lock

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "c9745ed1d9f207416be6d2e6f8de32d1f16199bf"
DIMENSION = 384


class EmbeddingsUnavailable(Exception):
    """Missing, corrupt, incompatible or unavailable local embedding resources."""


_loading = Lock()


@lru_cache(maxsize=1)
def _encoder():
    return load_encoder(allow_download=False)


def local_encoder():
    """One shared encoder. The cache alone would load a copy for each early request."""
    with _loading:
        return _encoder()


def load_encoder(*, allow_download=False):
    """Load only the pinned public model; never download at application runtime."""
    try:
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(
            MODEL_ID,
            revision=MODEL_REVISION,
            local_files_only=not allow_download,
            trust_remote_code=False,
            device="cpu",
        )
    except Exception as exc:
        raise EmbeddingsUnavailable("Local Sentence Transformer is unavailable") from exc


def encode(encoder, texts):
    import numpy as np

    try:
        matrix = np.asarray(
            encoder.encode(
                texts,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
                batch_size=64,
            ),
            dtype=np.float32,
        )
    except Exception as exc:
        raise EmbeddingsUnavailable("Sentence Transformer encoding failed") from exc
    if (
        matrix.shape != (len(texts), DIMENSION)
        or not np.isfinite(matrix).all()
        or not np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-4)
    ):
        raise EmbeddingsUnavailable("Encoder returned invalid vectors")
    return matrix
