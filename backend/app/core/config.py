"""Backend-only settings. Reading settings never opens a database or contacts a provider."""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    llm_provider: str = "gemini"
    llm_model: str = ""
    llm_api_key: SecretStr = SecretStr("")
    neo4j_uri: str = ""
    neo4j_username: str = ""
    neo4j_password: SecretStr = SecretStr("")
    profile_db_path: Path = Path("storage/profiles.sqlite3")
    chroma_path: Path = Path("storage/chroma")
    evidence_path: Path = Path("data/evidence")
    catalogue_path: Path = Path("data/processed/onet-31.0")
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator(
        "profile_db_path",
        "chroma_path",
        "evidence_path",
        "catalogue_path",
        mode="before",
    )
    @classmethod
    def resolve_local_path(cls, value: str | Path) -> Path:
        if not str(value).strip():
            raise ValueError("Local file paths cannot be empty")
        path = Path(value).expanduser()
        return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()

    @field_validator("allowed_origins")
    @classmethod
    def explicit_origins(cls, values: list[str]) -> list[str]:
        for value in values:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or "*" in value
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("Use explicit HTTP(S) origins without paths or wildcards")
            try:
                _ = parsed.port  # Access validates the numeric port range.
            except ValueError as exc:
                raise ValueError("Origin has an invalid port") from exc
        return list(dict.fromkeys(values))


@lru_cache
def get_settings() -> Settings:
    return Settings()
