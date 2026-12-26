"""Recommendation and inspection contracts."""

from typing import Literal

from pydantic import Field

from backend.app.schemas.careers import CareerSummary, CatalogueSchema, OccupationSource
from backend.app.schemas.common import Schema


class GraphReason(CatalogueSchema):
    occupation_id: str
    input_field: str
    input_text: str
    node_uid: str
    node_kind: str
    node_name: str
    element_id: str
    relationship: str
    source_file: str
    source_row: int
    scale_id: str | None
    value: float | None
    date: str | None
    match: Literal["exact", "lexical", "semantic"]
    similarity: float | None
    observation_weight: float = Field(ge=0, le=1)
    contribution: float = Field(ge=0, le=1)
    # Number of ranked careers that list the same concept. Lower means more distinctive.
    shared_by: int | None = None


class Basis(Schema):
    """Additive parts of one score, in the ranker's own units. Never percentages."""

    skills: float
    context: float
    learned: float


class Preparation(Schema):
    """Typical preparation reported for US workers. Not an entry requirement."""

    zone: str
    label: str
    education: str | None = None
    education_share: float | None = None


class Family(Schema):
    code: str
    title: str


class Question(Schema):
    """Something the student may confirm. Never a claim about them, and never a gap."""

    kind: Literal["skill", "activity"]
    key: str
    name: str


class ProfileStrength(Schema):
    level: Literal["none", "sparse", "limited", "good"]
    recognized: int
    distinctive: int
    context: int
    suggestions: list[str]
    questions: list[Question] = Field(default_factory=list)


class Recommendation(Schema):
    basis: Basis
    family: Family
    preparation: Preparation | None = None
    context_points: float = Field(default=0, ge=0)
    rank: int
    occupation: CareerSummary
    score: float = Field(allow_inf_nan=False)
    reasons: list[GraphReason]


class Recommendations(Schema):
    strategy: Literal["skills_joint"] = "skills_joint"
    method: Literal["cc-sk10-joint"] = "cc-sk10-joint"
    context_used: list[str] = Field(default_factory=list)
    generation: str
    checkpoint: str
    # False when this computer trained its own copy of the recipe. Results can differ slightly.
    published: bool = True
    candidates: int
    encoded: list[str]
    excluded: list[str]
    profile_strength: ProfileStrength
    suggestions: list[Recommendation]
    source: OccupationSource
    attribution: str
    persisted: Literal[False] = False


class LinkGroup(Schema):
    """One kind of O*NET link of a career, as the graph branch read it for this student."""

    relation: str
    count: int
    examples: list[str]
    score: float  # Student vector times relation vector, before the softmax.
    attention: float
    vector: list[float]


class ScoreTrace(Schema):
    """Every quantity behind one score. score = gcn + gmf + sum(evidence)."""

    occupation_id: str
    concepts: list[str]
    pool: list[float]
    context: list[str]
    student: list[float]
    root: list[float]
    attention: dict[str, float]
    neighborhood: list[float]
    factor: list[float]
    raw_gcn: float
    raw_gmf: float
    mean: float
    std: float
    scale: float
    gcn: float
    gmf: float
    learned: float
    size_correction: float
    features: dict[str, float]
    weights: dict[str, float]
    evidence: dict[str, float]
    score: float
    reconstructed: float
    links: list[LinkGroup] = Field(default_factory=list)
