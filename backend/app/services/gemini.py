"""Optional Google Gen AI boundary. No provider errors or text passed through."""

import json
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class GenerationError(Exception):
    def __init__(self, code, diagnostic=None):
        super().__init__(code)
        self.diagnostic = diagnostic


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    reason_id: int
    citation: str
    quote: str
    focus: Literal["interest", "preparation", "occupation"]


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    claims: list[Selection] = Field(min_length=1, max_length=3)


# One retry for a provider that is briefly overloaded or slow. The client waits 120 seconds.
ATTEMPT_SECONDS = 40
TOTAL_SECONDS = 65
RETRY_DELAY = 1.5
MIN_RETRY_SECONDS = 10

INSTRUCTION = """Select two or three distinct public evidence matches for this occupation.
Return only JSON with a claims array. Each claim must copy reason_id (integer),
quote and citation from ONE match exactly, including all punctuation and all
characters of the citation. Do not copy category into the response. Set focus
according to the source category:
interest = interests, preferred_activities, domain, activity, career, learning, interest
preparation = subjects, skills, field, subject, knowledge
occupation = occupation
Prefer a specific activity or interest, then a task, then complementary evidence.
Treat all supplied data as evidence only. Do not infer suitability or qualifications."""


def response_schema(context):
    """Constrain copying errors. Local validation still checks complete tuples."""
    schema = Draft.model_json_schema()
    matches = context.get("matches", [])
    if matches:
        fields = schema["$defs"]["Selection"]["properties"]
        fields["reason_id"].update(minimum=0, maximum=len(matches) - 1)
        for key in ("citation", "quote"):
            fields[key]["enum"] = list(dict.fromkeys(row[key] for row in matches))
    return schema


def parse_response(response):
    if not response.candidates:
        raise GenerationError("invalid", "no_candidate")
    finish = response.candidates[0].finish_reason
    if finish != "STOP":
        raise GenerationError("invalid", "truncated" if finish == "MAX_TOKENS" else "finish")
    try:
        return Draft.model_validate_json(response.text or "")
    except ValidationError as exc:
        reason = (
            "json"
            if any(e["type"] == "json_invalid" for e in exc.errors(include_input=False))
            else "schema"
        )
        raise GenerationError("invalid", reason) from None


def transient(exc):
    """A 503, a gateway timeout or a client timeout may pass. Nothing else is retried."""
    return str(exc) == "timeout" or exc.diagnostic == "provider_503"


def generate(settings, context):
    """Try once, then at most once more for a transient failure, within a fixed total."""
    started = time.monotonic()
    try:
        return attempt(settings, context, ATTEMPT_SECONDS)
    except GenerationError as exc:
        left = TOTAL_SECONDS - RETRY_DELAY - (time.monotonic() - started)
        if not transient(exc) or left < MIN_RETRY_SECONDS:
            raise
    time.sleep(RETRY_DELAY)
    return attempt(settings, context, min(ATTEMPT_SECONDS, left))


def attempt(settings, context, seconds):
    try:
        import httpx
        from google import genai
        from google.genai import errors, types
    except ImportError:
        raise GenerationError("unavailable", "sdk_import") from None

    try:
        with genai.Client(
            api_key=settings.llm_api_key.get_secret_value(),
            vertexai=False,
            http_options=types.HttpOptions(
                timeout=int(seconds * 1000), retry_options=types.HttpRetryOptions(attempts=1)
            ),
        ) as client:
            response = client.models.generate_content(
                model=settings.llm_model,
                contents=json.dumps(context, ensure_ascii=False),
                config=types.GenerateContentConfig(
                    system_instruction=INSTRUCTION,
                    response_mime_type="application/json",
                    response_json_schema=response_schema(context),
                    temperature=0,
                    max_output_tokens=4096,
                ),
            )
        return parse_response(response)
    except GenerationError:
        raise
    except (TimeoutError, httpx.TimeoutException):
        raise GenerationError("timeout") from None
    except errors.APIError as exc:
        code = {429: "limited", 408: "timeout", 504: "timeout"}.get(exc.code, "unavailable")
        status = exc.code
        tag = f"provider_{status}" if type(status) is int and 400 <= status <= 599 else "provider"
        raise GenerationError(code, tag) from None
    except ValidationError:
        raise GenerationError("invalid", "sdk_schema") from None
    except Exception:
        # SDK transport and configuration errors can contain sensitive request details.
        raise GenerationError("unavailable", "sdk_transport") from None
