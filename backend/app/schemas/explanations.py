"""Stateless request and source-bound explanation contract."""

from typing import Literal

from pydantic import Field, StrictBool

from backend.app.schemas.careers import OccupationSource
from backend.app.schemas.common import Schema, ShortText
from backend.app.schemas.evidence import RetrievedPassage, SourceReference
from backend.app.schemas.profiles import StudentProfile


class ExplanationRequest(Schema):
    profile: StudentProfile
    occupation_id: ShortText
    strategy: Literal["skills_joint"]
    generation: ShortText
    adult_consent: StrictBool


class LocalExplanationRequest(Schema):
    """Composed on this machine from local sources, so no consent is needed."""

    profile: StudentProfile
    occupation_id: ShortText
    strategy: Literal["skills_joint"] = "skills_joint"
    generation: ShortText


Section = Literal["overview", "skills", "interests", "tasks", "preparation", "next_checks"]


class Claim(Schema):
    kind: Literal["reason", "reported_absence", "reported_skill", "unknown"]
    text: str
    citation: RetrievedPassage
    section: Section
    # The exact statement and source row behind this claim. The citation holds its passage.
    quote: str
    reference: SourceReference
    # The student's own entries that this claim is about, as typed.
    inputs: list[str] = Field(default_factory=list)
    # Selected by Gemini. Always false in a local explanation.
    highlighted: bool = False


class SummaryLine(Schema):
    text: str
    # Zero-based positions in claims. Every line restates only these claims.
    supported_by: list[int] = Field(min_length=1)


class Explanation(Schema):
    occupation_id: str
    generation: str
    # Null when a local explanation was composed without the evidence index.
    index_generation: str | None
    mode: Literal["gemini", "local"]
    summary: list[SummaryLine] = Field(default_factory=list)
    # Entries with no O*NET observation for this career at the ranker's own cut-off.
    without_evidence: list[str] = Field(default_factory=list)
    persisted: Literal[False] = False
    claims: list[Claim] = Field(min_length=1)
    attribution: str
    source: OccupationSource
