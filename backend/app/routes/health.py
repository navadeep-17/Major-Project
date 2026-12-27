"""Lightweight liveness and an explicit, local-only readiness diagnostic."""

from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.services.ranking import ModelUnavailable

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class Readiness(BaseModel):
    catalogue: bool = False
    model: bool = False
    context_graph: bool = False
    evidence_index: bool = False
    encoder: bool = False


@router.get("/health")
def health() -> HealthResponse:
    return HealthResponse()


@router.get("/ready", responses={503: {"model": Readiness}})
def readiness(request: Request, response: Response) -> Readiness:
    """Ranking needs the catalogue, context graph and model. Evidence search is optional."""
    response.headers["Cache-Control"] = "no-store"
    state = request.app.state
    checks = Readiness()
    try:
        snapshot = state.catalogue.snapshot()
    except CatalogueUnavailable:
        response.status_code = 503
        return checks
    checks.catalogue = True

    try:
        from backend.app.services.ranking.inference import bundle

        bundle(snapshot.generation)
        checks.model = True
    except (ImportError, ModelUnavailable):
        response.status_code = 503

    from backend.app.services import context_graph
    from backend.app.services.embeddings import EmbeddingsUnavailable, local_encoder
    from backend.app.services.evidence_corpus import EvidenceUnavailable
    from backend.app.services.retrieval import open_index

    # Every ranked career reads preparation data, even without student context.
    try:
        context_graph.graph()
        checks.context_graph = True
    except (OSError, ValueError):
        response.status_code = 503

    try:
        open_index(snapshot, state.chroma_path)
        checks.evidence_index = True
    except EvidenceUnavailable:
        pass
    try:
        local_encoder()
        checks.encoder = True
    except EmbeddingsUnavailable:
        pass
    return checks
