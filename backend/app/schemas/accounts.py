"""Private actions. Account names are pseudonyms, not email addresses."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, field_validator

from backend.app.schemas.common import Schema, ShortText
from backend.app.schemas.learning import PlanRequest, Roadmap
from backend.app.schemas.profiles import StudentProfile


class Password(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    password: SecretStr = Field(min_length=15, max_length=128)

    @field_validator("password")
    @classmethod
    def not_blank(cls, value):
        text = value.get_secret_value()
        # Half of a surrogate pair is valid JSON but cannot be stored or hashed.
        if not text.strip() or any("\ud800" <= ch <= "\udfff" for ch in text):
            raise ValueError("Use a passphrase")
        return value


class Credentials(Password):
    username: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,40}$")


class Consent(Schema):
    enabled: StrictBool


class Item(Schema):
    item: int = Field(strict=True, ge=1, le=2**63 - 1)


class Progress(Item):
    resource: ShortText
    state: Literal["not_started", "in_progress", "completed"]
    milestone: StrictBool


class Career(Schema):
    occupation_id: ShortText


class SaveRecommendation(Career):
    profile: StudentProfile
    generation: ShortText
    strategy: Literal["skills_joint"]


class SaveRoadmap(Schema):
    inputs: PlanRequest
    plan: Roadmap
