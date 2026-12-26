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
    # What the student said about this item: the role they gave it, or how open it is.
    student: str | None = None
    # Google receives this quote and that role if the student asks Gemini to write.
    can_send: bool = False


class SummaryLine(Schema):
    text: str
    # Zero-based positions in claims. Every line restates only these claims.
    supported_by: list[int] = Field(min_length=1)


Topic = Literal["skills", "interests", "work", "preparation", "resources"]


class NarrativeSource(Schema):
    """Cited text shown beside a generated sentence, copied from O*NET or a reviewed resource."""

    text: str
    note: str
    student: str
    reference: SourceReference | None
    url: str | None


class NarrativeSentence(Schema):
    topic: Topic
    text: str
    sources: list[NarrativeSource] = Field(min_length=1)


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
    # Written by Gemini and accepted by the local check. Empty in a local explanation.
    narrative: list[NarrativeSentence] = Field(default_factory=list)
    # The topic left out because one of its sentences failed that check.
    withheld: Topic | None = None
    attribution: str
    source: OccupationSource
