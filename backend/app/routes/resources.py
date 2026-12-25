"""Stateless roadmap for a selected career."""

from fastapi import APIRouter, HTTPException, Request

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.routes.careers import unavailable
from backend.app.schemas.learning import PlanRequest, Roadmap

router = APIRouter(prefix="/careers", tags=["learning"])


@router.post("/{occupation_id}/roadmap", response_model=Roadmap)
def roadmap(request: Request, occupation_id: str, payload: PlanRequest):
    from backend.app.services.learning_plan import InvalidObjective, build_plan

    try:
        snapshot = request.app.state.catalogue.snapshot()
        if occupation_id not in snapshot.offsets:
            raise HTTPException(404, detail={"message": "Career not found."})
        if payload.generation and payload.generation != snapshot.generation:
            raise HTTPException(409, detail={"message": "Catalogue changed. Reload the career."})
        return build_plan(snapshot, occupation_id, payload, request.app.state.chroma_path)
    except InvalidObjective:
        raise HTTPException(
            422, detail={"message": "Choose distinct skills listed for this career."}
        ) from None
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc
