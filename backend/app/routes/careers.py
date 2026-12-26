"""Read-only career browsing; never personal ranking or eligibility assessment."""

from collections import Counter
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.schemas.careers import CareerDetailResponse, CareerListResponse, FamilyCount
from backend.app.schemas.evidence import EvidenceRequest, EvidenceResponse
from backend.app.schemas.gaps import GapAnalysis, GapRequest

router = APIRouter(prefix="/careers", tags=["careers"])


def unavailable(exc):
    message = (
        "Occupation data is not installed. Import the local O*NET catalogue before browsing."
        if exc.code == "catalogue_missing"
        else "Local occupation data failed checks. Re-import the catalogue before browsing."
    )
    return HTTPException(status_code=503, detail={"code": exc.code, "message": message})


@router.get("", response_model=CareerListResponse)
def list_careers(
    request: Request,
    q: Annotated[str, Query(max_length=120)] = "",
    family: Annotated[str | None, Query(pattern=r"^[0-9]{2}$")] = None,
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
):
    from backend.app.services.families import FAMILIES

    try:
        snapshot = request.app.state.catalogue.snapshot()
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc
    query = " ".join(q.split())
    needle = query.casefold()
    matches = [
        item
        for item in snapshot.summaries
        if needle in snapshot.search_text[item.occupation_id] or needle in item.occupation_id
    ]
    # Counted before the family filter, so every family stays one step away.
    counts = Counter(item.occupation_id[:2] for item in matches)
    if family:
        matches = [item for item in matches if item.occupation_id.startswith(family)]
    total = len(matches)
    pages = (total + page_size - 1) // page_size
    start = (page - 1) * page_size
    return CareerListResponse(
        items=matches[start : start + page_size],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=pages,
        has_next=page < pages,
        has_previous=page > 1 and pages > 0,
        query=query,
        family=family,
        families=[
            FamilyCount(code=code, title=title, count=counts[code])
            for code, title in FAMILIES.items()
            if counts[code]
        ],
        generation=snapshot.generation,
        source=snapshot.source,
        attribution=snapshot.attribution,
    )


@router.get("/{occupation_id}", response_model=CareerDetailResponse)
def career_detail(request: Request, occupation_id: str):
    try:
        repository = request.app.state.catalogue
        snapshot = repository.snapshot()
        if occupation_id not in snapshot.offsets:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "career_not_found",
                    "message": "This occupation ID was not found.",
                },
            )
        career = repository.detail(snapshot, occupation_id)
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc
    return CareerDetailResponse(
        career=career, generation=snapshot.generation, attribution=snapshot.attribution
    )


@router.post("/{occupation_id}/evidence", response_model=EvidenceResponse)
def career_evidence(request: Request, occupation_id: str, payload: EvidenceRequest):
    from backend.app.services.embeddings import EmbeddingsUnavailable
    from backend.app.services.evidence_corpus import EvidenceUnavailable
    from backend.app.services.retrieval import retrieve

    try:
        snapshot = request.app.state.catalogue.snapshot()
        if occupation_id not in snapshot.offsets:
            raise HTTPException(
                status_code=404,
                detail={
                    "code": "career_not_found",
                    "message": "This occupation ID was not found.",
                },
            )
        return retrieve(snapshot, request.app.state.chroma_path, occupation_id, payload)
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc
    except (EvidenceUnavailable, EmbeddingsUnavailable) as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "evidence_unavailable",
                "message": (
                    "Build the matching local evidence index before requesting source passages."
                ),
            },
        ) from exc


@router.post("/{occupation_id}/skill-gaps", response_model=GapAnalysis)
def skill_gaps(request: Request, occupation_id: str, payload: GapRequest):
    from backend.app.services.gap_service import compare_skills
    from backend.app.services.graph_service import GRAPH_SCHEMA

    try:
        snapshot = request.app.state.catalogue.snapshot()
        if occupation_id not in snapshot.offsets:
            raise HTTPException(
                404,
                detail={"code": "career_not_found", "message": "This occupation ID was not found."},
            )
        if payload.generation not in (
            None,
            snapshot.generation,
            f"{GRAPH_SCHEMA}:{snapshot.generation}",
        ):
            raise HTTPException(
                409,
                detail={
                    "code": "stale_catalogue",
                    "message": "The catalogue changed. Refresh this career.",
                },
            )
        return compare_skills(snapshot, occupation_id, payload.profile)
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc


@router.get("/{occupation_id}/context")
def preparation(occupation_id: str, request: Request):
    """Reviewed public observations only. No student qualifications inferred."""
    from backend.app.services.context_graph import GEN, graph, unique

    try:
        snap = request.app.state.catalogue.snapshot()
        if snap.generation != GEN or occupation_id not in snap.offsets:
            raise HTTPException(404, "Context unavailable for this catalogue or code")
        from backend.app.services.context_graph import zone_reference

        items = []
        reference = None
        related = []
        for r, n in unique(graph(), occupation_id):
            if n["kind"] == "JobZone":
                reference = zone_reference(r, n)
            if n["kind"] == "Occupation" and len(related) < 3:
                related.append(
                    dict(code=r["key"].split(":")[1], name=n["name"], row=r["source_row"])
                )
            if n["kind"] in ("Knowledge", "JobZone", "Task", "Education"):
                items.append(
                    dict(
                        kind=n["kind"],
                        name=n["name"],
                        row=r["source_row"],
                        file=r["source_file"],
                        scale=r.get("scale_id"),
                        value=r.get("value"),
                        date=r["date"],
                    )
                )
        return dict(
            generation=GEN,
            observations=items,
            attribution=snap.attribution,
            zone=reference,
            related=related,
        )
    except (CatalogueUnavailable, ValueError, OSError):
        raise HTTPException(503, "Verified context pack unavailable") from None
