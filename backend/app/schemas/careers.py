"""Read-only contracts matching the inspected normalized O*NET 31.0 catalogue."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class CatalogueSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class OccupationSource(CatalogueSchema):
    publisher: str = Field(min_length=1)
    release: Literal["31.0"]
    release_date: str
    source_url: HttpUrl
    archive_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    retrieved_at: str
    jurisdiction: Literal["US"]
    india_pathway_applicability: Literal["unassessed"]
    license_url: HttpUrl


class ElementObservation(CatalogueSchema):
    element_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str | None
    source_file: str = Field(min_length=1)
    source_row: int = Field(ge=2)


class RatingObservation(ElementObservation):
    scale_id: str
    scale_name: str
    value: float
    date: str
    domain_source: str
    n: int | None = None
    standard_error: float | None = None
    lower_ci_bound: float | None = None
    upper_ci_bound: float | None = None
    recommend_suppress: bool | None = None
    not_relevant: bool | None = None


class SoftwareObservation(ElementObservation):
    workplace_example: str
    hot_technology: bool | None
    in_demand: bool | None


class CareerSummary(CatalogueSchema):
    occupation_id: str = Field(pattern=r"^[0-9]{2}-[0-9]{4}\.[0-9]{2}$")
    title: str = Field(min_length=1)
    description: str | None
    source: OccupationSource
    source_file: Literal["Occupation Data.txt"]


class CareerDetail(CareerSummary):
    career_interest_types: list[RatingObservation] | None
    specific_interest_areas: list[RatingObservation] | None
    essential_skills: list[RatingObservation] | None
    transferable_skills: list[RatingObservation] | None
    work_activities: list[RatingObservation] | None
    software_skills: list[SoftwareObservation] | None


class FamilyCount(CatalogueSchema):
    """One official occupation group, with how many of the searched careers it holds."""

    code: str = Field(pattern=r"^[0-9]{2}$")
    title: str
    count: int


class CareerListResponse(CatalogueSchema):
    items: list[CareerSummary]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_previous: bool
    query: str
    family: str | None
    families: list[FamilyCount]
    generation: str
    source: OccupationSource
    attribution: str


class CareerDetailResponse(CatalogueSchema):
    career: CareerDetail
    generation: str
    attribution: str
