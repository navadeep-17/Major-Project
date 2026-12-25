"""Stateless exploration using the existing profile validation semantics."""

from fastapi import APIRouter, HTTPException, Request

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.routes.careers import unavailable
from backend.app.schemas.common import Schema, ShortText
from backend.app.schemas.explanations import (
    Explanation,
    ExplanationRequest,
    LocalExplanationRequest,
)
from backend.app.schemas.guidance import ScoreTrace, SkillPreview
from backend.app.schemas.profiles import StudentProfile

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


class ContextSearch(Schema):
    query: ShortText


@router.post("/context")
def context_search(payload: ContextSearch, request: Request):
    from backend.app.services.context_graph import GEN
    from backend.app.services.context_rank import search
    from backend.app.services.resume_parser import NEGATION

    origin = request.headers.get("origin")
    if origin is not None and origin not in request.app.state.settings.allowed_origins:
        raise HTTPException(403, "Untrusted origin.")
    try:
        if request.app.state.catalogue.snapshot().generation != GEN:
            raise ValueError
        return [] if NEGATION.search(payload.query) else search(payload.query)
    except (CatalogueUnavailable, OSError, ValueError):
        raise HTTPException(503, "Verified context graph unavailable.") from None


@router.post("/skills", response_model=SkillPreview)
def skills(profile: StudentProfile, request: Request):
    return _skills(profile, request)


@router.post("/skills/inspect", response_model=list[ScoreTrace])
def inspect_scores(profile: StudentProfile, request: Request):
    traces = []
    _skills(profile, request, traces)
    return traces


def _skills(profile, request, traces=None):
    from backend.app.services.ranking.skills import ModelUnavailable, skills_preview

    origin = request.headers.get("origin")
    if origin is not None and origin not in request.app.state.settings.allowed_origins:
        raise HTTPException(403, "Untrusted origin.")
    try:
        if traces is None:
            return skills_preview(profile, request.app.state)
        return skills_preview(profile, request.app.state, diagnostics=traces)
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc
    except ModelUnavailable:
        raise HTTPException(
            503,
            "Skills model unavailable. Run python -m scripts.restore_model. No fallback.",
        ) from None


@router.post("/explain", response_model=Explanation)
def explain_recommendation(payload: ExplanationRequest, request: Request):
    check_origin(request)
    if not payload.adult_consent:
        raise HTTPException(
            403, detail={"code": "consent_required", "message": "Adult consent required."}
        )
    from backend.app.services.explanations import explain

    return explained(explain, payload, request)


@router.post("/explain/local", response_model=Explanation)
def explain_locally(payload: LocalExplanationRequest, request: Request):
    """The same cited evidence, composed on this machine. Nothing is sent to a provider."""
    check_origin(request)
    from backend.app.services.explanations import explain_local

    return explained(explain_local, payload, request)


def check_origin(request):
    origin = request.headers.get("origin")
    if origin is not None and origin not in request.app.state.settings.allowed_origins:
        raise HTTPException(403, detail={"code": "origin", "message": "Untrusted origin."})


def explained(compose, payload, request):
    from backend.app.services.embeddings import EmbeddingsUnavailable
    from backend.app.services.evidence_corpus import EvidenceUnavailable
    from backend.app.services.gemini import GenerationError
    from backend.app.services.ranking import ModelUnavailable

    try:
        return compose(payload, request.app.state)
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc
    except ModelUnavailable:
        raise HTTPException(
            503,
            detail={
                "code": "model_unavailable",
                "message": "Frozen model unavailable. Restore the matching local checkpoint.",
            },
        ) from None
    except (EvidenceUnavailable, EmbeddingsUnavailable):
        raise HTTPException(
            503,
            detail={
                "code": "evidence_unavailable",
                "message": "Install the matching local embeddings and evidence index first.",
            },
        ) from None
    except GenerationError as exc:
        code = str(exc)
        status, message = {
            "stale": (409, "Refresh your recommendations before requesting an explanation."),
            "insufficient": (422, "No retrieved evidence supports this match."),
            "invalid": (502, "The explanation could not be verified and was discarded."),
            "limited": (429, "Gemini rate limit reached. Try again later."),
            "timeout": (504, "Gemini timed out. Try again later."),
            "unavailable": (
                503,
                "Gemini is unavailable. Check the backend configuration or try later.",
            ),
        }[code]
        detail = {"code": code, "message": message}
        if exc.diagnostic:
            detail["diagnostic"] = exc.diagnostic
        raise HTTPException(status, detail=detail) from None
