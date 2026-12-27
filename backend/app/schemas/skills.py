"""Stateless canonical catalogue skill lookup."""

from typing import Literal

from pydantic import Field

from backend.app.schemas.careers import OccupationSource
from backend.app.schemas.common import Schema, ShortText


class SkillNormalizationRequest(Schema):
    skills: list[ShortText] = Field(default_factory=list, max_length=50)


class SkillCandidate(Schema):
    element_id: str
    name: str
    description: str | None
    # False for a tool that comparisons know but the trained ranker does not.
    used_in_ranking: bool | None = True
    match: Literal[
        "exact_name", "reviewed_alias", "completion", "semantic", "token_overlap", "text_similarity"
    ]


class SkillMapping(Schema):
    input: str
    status: Literal["exact", "ambiguous", "candidates", "unmapped"]
    canonical_element_id: str | None = None
    candidates: list[SkillCandidate] = Field(default_factory=list)


class SkillNormalizationResponse(Schema):
    method: Literal["canonical-skill-lexical-v1", "confirmed-concept-review-v1"] = (
        "canonical-skill-lexical-v1"
    )
    generation: str
    source: OccupationSource
    attribution: str
    mappings: list[SkillMapping]
