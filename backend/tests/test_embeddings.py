"""The encoder boundary rejects vectors that would corrupt similarity."""

import pytest

from backend.app.services.embeddings import DIMENSION, EmbeddingsUnavailable, encode

np = pytest.importorskip("numpy")


class Encoder:
    def __init__(self, matrix):
        self.matrix = np.asarray(matrix, dtype=np.float32)

    def encode(self, texts, **kwargs):
        assert kwargs["normalize_embeddings"] is True
        return self.matrix


def test_unit_vectors_pass_unchanged():
    matrix = np.eye(2, DIMENSION)
    assert (encode(Encoder(matrix), ["a", "b"]) == matrix).all()


@pytest.mark.parametrize(
    "matrix",
    [
        np.zeros((2, DIMENSION)),
        np.eye(1, DIMENSION),
        np.eye(2, DIMENSION - 1),
        np.full((2, DIMENSION), np.nan),
    ],
)
def test_invalid_vectors_are_rejected(matrix):
    with pytest.raises(EmbeddingsUnavailable):
        encode(Encoder(matrix), ["a", "b"])
