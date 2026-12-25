"""Bounded, source-linked evidence retrieval without profile persistence."""

from typing import Literal

from pydantic import Field

from backend.app.schemas.careers import CatalogueSchema, OccupationSource
from backend.app.schemas.common import Schema, ShortText

Topic = Literal[
    "overview",
    "skills",
    "interests",
    "activities",
    "software",
    "knowledge",
    "tasks",
    "detailed",
    "preparation",
]


class EvidenceRequest(Schema):
    topic: Topic = "overview"
    query: ShortText | None = None
    limit: int = Field(default=4, strict=True, ge=1, le=6)


class SourceReference(CatalogueSchema):
    source_file: str
    source_field: str
    source_row: int | None
    element_id: str | None
    scale_id: str | None
    value: float | None
    date: str | None


class EvidencePassage(CatalogueSchema):
    evidence_id: str
    occupation_id: str
    title: str
    topic: Topic
    excerpt: str
    references: list[SourceReference] = Field(min_length=1)


class RetrievedPassage(EvidencePassage):
    # Cosine of the passage or of its best single statement. 1 for an exact source join.
    similarity: float = Field(ge=-1, le=1)
    # The one statement in the excerpt that is closest to the query, copied verbatim.
    highlight: str | None = None
    retrieval: Literal["vector", "source_join"] = "vector"


class EvidenceResponse(CatalogueSchema):
    status: Literal["ready", "insufficient_evidence"]
    method: Literal["extractive-evidence-v1"] = "extractive-evidence-v1"
    persisted: Literal[False] = False
    occupation_id: str
    index_generation: str
    catalogue_generation: str
    source: OccupationSource
    attribution: str
    message: str
    passages: list[RetrievedPassage] = Field(max_length=6)
