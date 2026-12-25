"""Stateless roadmap contracts and reviewed resource metadata."""

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, Field, model_validator

from backend.app.schemas.careers import OccupationSource
from backend.app.schemas.common import LongText, Schema, ShortText
from backend.app.schemas.evidence import SourceReference
from backend.app.schemas.gaps import GapRequest, SkillComparison, TechnicalComparison

Kind = Literal["course", "guide", "documentation"]
PROVIDERS = {
    "www.postgresql.org": "PostgreSQL Global Development Group",
    "docs.djangoproject.com": "Django Software Foundation",
    "matlabacademy.mathworks.com": "MathWorks",
    "ngspice.sourceforge.io": "ngspice",
    "ocw.mit.edu": "MIT OpenCourseWare",
    "docs.python.org": "Python Software Foundation",
    "learn.saylor.org": "Saylor University",
    "developers.google.com": "Google for Developers",
    "pressbooks.ccconline.org": "Colorado Community Colleges Online",
    "openstax.org": "OpenStax",
    "www.itl.nist.gov": "NIST",
    "support.microsoft.com": "Microsoft Support",
    "learn.microsoft.com": "Microsoft Learn",
    "cran.r-project.org": "The R Project",
    "ubuntu.com": "Canonical",
    "git-scm.com": "Git Project",
    "developer.mozilla.org": "MDN Web Docs",
    "learn.arcgis.com": "Esri",
    "learn.sas.com": "SAS Institute",
    "help.tableau.com": "Tableau",
    "trailhead.salesforce.com": "Salesforce Trailhead",
    "pandas.pydata.org": "pandas",
    "numpy.org": "NumPy",
    "www.tensorflow.org": "TensorFlow",
    "docs.pytorch.org": "PyTorch",
    "docs.docker.com": "Docker",
    "kubernetes.io": "Kubernetes",
    "docs.aws.amazon.com": "Amazon Web Services",
}
Identifier = Annotated[str, Field(pattern=r"^[a-z0-9-]{1,60}$")]


class Resource(Schema):
    id: Identifier
    title: ShortText
    provider: ShortText
    url: str = Field(max_length=500)
    skill_ids: list[ShortText] = Field(min_length=1, max_length=35)
    kind: Kind
    difficulty: ShortText | None
    prerequisites: LongText | None
    requires: list[Identifier] = Field(default_factory=list, max_length=20)
    access: LongText
    cost_inr: int | None = Field(strict=True, ge=0)
    certification: Literal["free", "paid", "not_offered", "unknown"]
    hours: float | None = Field(strict=True, gt=0, le=10000)
    activity: LongText
    milestone: LongText
    reviewed_at: AwareDatetime
    verified_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def trusted(self):
        parts = urlsplit(self.url)
        if (
            parts.scheme != "https"
            or PROVIDERS.get(parts.netloc) != self.provider
            or parts.fragment
            or not parts.path.startswith("/")
            or "\\" in self.url
        ):
            raise ValueError("Use a direct, approved provider URL")
        if self.requires and not self.prerequisites:
            raise ValueError("Document the provider prerequisite before linking it")
        return self


class Preferences(Schema):
    weekly_hours: float | None = Field(None, strict=True, ge=0.25, le=168)
    target_weeks: int | None = Field(None, strict=True, ge=1, le=520)
    budget_inr: int | None = Field(None, strict=True, ge=0, le=10000000)
    preferred_types: list[Kind] = Field(default_factory=list, max_length=3)


class PlanRequest(GapRequest):
    objective_ids: list[ShortText] | None = Field(None, max_length=35)
    preferences: Preferences = Field(default_factory=Preferences)


class Practice(Schema):
    """A step tied to one published task of the career. It works without any resource."""

    text: str
    # The exact O*NET statement and its source row.
    task: str
    reference: SourceReference
    # O*NET does not link skills to tasks. Say how this task was chosen.
    basis: Literal["closest_wording", "leading_task"]


class Objective(Schema):
    skill: SkillComparison | TechnicalComparison
    basis: Literal["reported_need", "student_choice"]
    resource_id: str | None
    issue: str | None
    practice: Practice | None = None


class Step(Schema):
    resource: Resource
    prerequisite_for: list[str]
    end_week: int | None
    start_week: int | None = None
    # Titles this plan leaves out because the student reports the skills they teach.
    assumes: list[str] = Field(default_factory=list)
    # The last review is more than 90 days old. Check that the page still fits.
    needs_recheck: bool = False


class Roadmap(Schema):
    status: Literal[
        "ready", "partial", "insufficient_information", "insufficient_evidence", "unavailable"
    ]
    occupation_id: str
    title: str
    generation: str
    source: OccupationSource
    persisted: Literal[False] = False
    objectives: list[Objective]
    steps: list[Step]
    total_hours: float | None
    total_cost_inr: int | None
    timing: Literal["within_target", "over_target", "unknown"]
    message: str
