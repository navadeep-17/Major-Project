"""Stateless, consent-gated raw uploads. No multipart spooling or account writes."""

import asyncio
import threading
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from starlette.concurrency import run_in_threadpool

from backend.app.repositories.catalogue import CatalogueUnavailable
from backend.app.routes.careers import unavailable
from backend.app.schemas.common import Schema, ShortText
from backend.app.schemas.skills import SkillMapping

router = APIRouter(prefix="/resumes", tags=["resumes"])
MAX_BYTES = 2 * 1024 * 1024
SLOTS = threading.BoundedSemaphore(2)
TYPES = {
    "application/pdf": ("pdf", b"%PDF-"),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
        "docx",
        b"PK\x03\x04",
    ),
}


class Entry(Schema):
    text: ShortText
    line: int = Field(gt=0)


class Suggestion(Schema):
    line: int = Field(gt=0)
    mapping: SkillMapping


class Concept(Schema):
    element_id: str
    name: str
    description: str | None


class Review(Schema):
    vocabulary: list[Concept]
    persisted: Literal[False] = False
    generation: str
    skills: list[Suggestion]
    qualifications: list[Entry]
    projects: list[Entry]
    certifications: list[Entry]


def flag(mappings, snapshot):
    # Unknown until the current catalogue and model have been checked together.
    for mapping in mappings:
        for candidate in mapping.candidates:
            candidate.used_in_ranking = None
    try:
        from backend.app.services.concept_review import mark_unranked
    except ImportError:
        return  # Reading a résumé doesn't need the model's packages.
    mark_unranked(mappings, snapshot)


def review(data, kind, repository):
    from backend.app.services.resume_parser import InvalidDocument, parse, proposals

    try:
        text = parse(data, kind)
        if not any(c.isalnum() for c in text):
            message = (
                (
                    "No readable text. Scanned or blank PDFs need a text-based export. "
                    "OCR is unavailable."
                )
                if kind == "pdf"
                else "This document has no readable text."
            )
            raise HTTPException(422, message)
        snapshot = repository.snapshot()
        found = proposals(text, snapshot.skill_concepts, snapshot.software_concepts)
        flag([row["mapping"] for row in found["skills"]], snapshot)
        return Review(
            generation=snapshot.generation,
            vocabulary=[
                Concept.model_validate(c, from_attributes=True) for c in snapshot.skill_concepts
            ],
            **found,
        )
    except CatalogueUnavailable as exc:
        raise unavailable(exc) from exc
    except (ImportError, OSError):
        raise HTTPException(
            503, "Local résumé parsing is unavailable. Enter details manually."
        ) from None
    except (InvalidDocument, ValueError):
        raise HTTPException(
            422, "Invalid, protected or overly complex document. Try a plain export."
        ) from None


@router.post(
    "/review",
    response_model=Review,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {mime: {"schema": {"type": "string", "format": "binary"}} for mime in TYPES},
        }
    },
)
async def upload(request: Request):
    if request.headers.get("x-resume-consent") != "review":
        raise HTTPException(403, "Consent is required for this review.")
    mime = request.headers.get("content-type", "").lower()
    if mime not in TYPES or request.headers.get("content-encoding", "identity") != "identity":
        raise HTTPException(415, "Choose a PDF or DOCX document.")
    kind, signature = TYPES[mime]
    size = request.headers.get("content-length")
    if size and (
        not size.isascii() or not size.isdecimal() or len(size) > 10 or int(size) > MAX_BYTES
    ):
        raise HTTPException(413, "Choose a file up to 2 MiB.")
    if not SLOTS.acquire(blocking=False):
        raise HTTPException(429, "The local parser is busy. Please retry shortly.")
    try:
        data = bytearray()
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(data) + len(chunk) > MAX_BYTES:
                    raise HTTPException(413, "Choose a file up to 2 MiB.")
                data.extend(chunk)
        if not data.startswith(signature):
            raise HTTPException(415, "The file signature does not match its type.")
        return await run_in_threadpool(review, data, kind, request.app.state.catalogue)
    except TimeoutError:
        raise HTTPException(408, "Upload timed out. Please try again.") from None
    finally:
        SLOTS.release()
