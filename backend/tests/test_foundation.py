"""Verify validation semantics, privacy boundary, CORS and integration-free startup."""

import json
import os
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.app.core.config import PROJECT_ROOT, Settings
from backend.app.main import create_app
from backend.app.schemas.feedback import Feedback
from backend.app.schemas.profiles import StudentProfile


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        _env_file=None,
        llm_api_key="",
        neo4j_uri="",
        neo4j_password="",
        profile_db_path=tmp_path / "profiles.sqlite3",
        chroma_path=tmp_path / "chroma",
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client
    assert list(tmp_path.iterdir()) == []


def minimal_profile():
    return {"education": {"level": "Secondary school", "field_of_study": "Undecided"}}


def test_health_without_ai_or_databases(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    # Check startup in a fresh interpreter, not modules imported by pytest collection.
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
from fastapi.testclient import TestClient
from backend.app.core.config import Settings
from backend.app.main import create_app

with TestClient(create_app(Settings(_env_file=None))) as client:
    assert client.get("/health").status_code == 200
for module in ["neo4j", "chromadb", "sentence_transformers", "torch", "google.genai",
               "pypdf", "defusedxml", "psutil"]:
    assert module not in sys.modules
allowed = {"backend.app.services.ranking"}
assert not any(
    name.startswith("backend.app.services.") and name not in allowed for name in sys.modules
)
""",
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )


def test_only_implemented_routes_registered(client):
    schema = client.get("/openapi.json").json()
    assert set(schema["paths"]) == {
        "/account/register",
        "/account/login",
        "/account/logout",
        "/account/delete",
        "/account/session",
        "/account/dashboard",
        "/account/consent",
        "/account/profile",
        "/account/bookmark",
        "/account/recommendation",
        "/account/roadmap",
        "/account/progress",
        "/account/remove",
        "/account/feedback",
        "/account/feedback/withdraw",
        "/health",
        "/ready",
        "/profiles/validate",
        "/resumes/review",
        "/careers",
        "/careers/{occupation_id}",
        "/careers/{occupation_id}/evidence",
        "/careers/{occupation_id}/skill-gaps",
        "/careers/{occupation_id}/roadmap",
        "/recommendations/context",
        "/careers/{occupation_id}/context",
        "/recommendations/skills",
        "/recommendations/skills/inspect",
        "/recommendations/explain",
        "/recommendations/explain/local",
        "/skills/normalize",
    }
    assert client.post("/recommendations", json=minimal_profile()).status_code == 404


def test_normalization_and_honest_response(client):
    payload = json.loads(
        (PROJECT_ROOT / "data/demo/profile.example.json").read_text(encoding="utf-8")
    )
    payload["education"]["field_of_study"] = "  Environmental    studies  "
    payload["skills"] *= 2
    response = client.post("/profiles/validate", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "validated"
    assert body["persisted"] is False
    assert "not been saved" in body["message"]
    assert body["profile"]["education"]["field_of_study"] == "Environmental studies"
    assert body["profile"]["subjects"] == ["Ecology", "Statistics"]
    assert len(body["profile"]["skills"]) == 1
    assert response.headers["cache-control"] == "no-store"


def test_no_experience_resume_or_skills_required(client):
    response = client.post("/profiles/validate", json=minimal_profile())
    assert response.status_code == 200
    profile = response.json()["profile"]
    assert profile["skills"] == []
    assert profile["preferences"]["further_study"] is None
    assert profile["preferences"]["willing_to_relocate"] is None


@pytest.mark.parametrize("discipline", ["Fine Arts", "Nursing", "Agriculture", "Law", "工程学"])
def test_disciplines_are_not_restricted(client, discipline):
    payload = minimal_profile()
    payload["education"]["field_of_study"] = discipline
    assert client.post("/profiles/validate", json=payload).status_code == 200


@pytest.mark.parametrize("value", ["", "   ", 23, "x" * 121])
def test_invalid_education_has_useful_private_errors(client, value):
    payload = minimal_profile()
    payload["education"]["level"] = value
    response = client.post("/profiles/validate", json=payload)
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert errors[0]["loc"] == ["body", "education", "level"]
    assert "input" not in errors[0]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"education": {}},
        {
            "education": {"level": None, "field_of_study": None, "stage": "unknown"},
            "skills": [],
            "interests": [],
            "preferred_activities": [],
            "goals": [],
        },
    ],
)
def test_incomplete_profiles_preserve_unknowns(client, payload):
    response = client.post("/profiles/validate", json=payload)
    assert response.status_code == 200
    result = response.json()
    assert result["persisted"] is False
    profile = result["profile"]
    assert profile["education"] == {"level": None, "field_of_study": None, "stage": "unknown"}
    assert profile["skills"] == []
    assert profile["interests"] == []
    assert profile["preferred_activities"] == []
    assert profile["goals"] == []
    assert profile["preferences"]["target_jurisdiction"] is None
    assert profile["preferences"]["willing_to_relocate"] is None
    assert profile["preferences"]["further_study"] is None
    assert "recommendations" not in result


@pytest.mark.parametrize("education", [None, "Bachelor's", []])
def test_malformed_education_container_is_rejected(client, education):
    assert client.post("/profiles/validate", json={"education": education}).status_code == 422


def test_unknown_fields_are_not_silently_accepted(client):
    payload = minimal_profile() | {"resume": "sensitive-example"}
    response = client.post("/profiles/validate", json=payload)
    assert response.status_code == 422
    assert "sensitive-example" not in response.text


def test_unknown_is_not_false_and_skills_not_verified(client):
    payload = minimal_profile() | {"skills": [{"name": "Painting"}]}
    profile = client.post("/profiles/validate", json=payload).json()["profile"]
    assert profile["skills"][0] == {
        "name": "Painting",
        "possession": "unknown",
        "proficiency": "unknown",
        "source": "self_reported",
    }
    payload["preferences"] = {"further_study": False}
    assert (
        client.post("/profiles/validate", json=payload).json()["profile"]["preferences"][
            "further_study"
        ]
        is False
    )
    payload["preferences"]["further_study"] = "false"
    assert client.post("/profiles/validate", json=payload).status_code == 422
    payload.pop("preferences")
    payload["skills"][0]["source"] = "verified"
    assert client.post("/profiles/validate", json=payload).status_code == 422


def test_conflicting_skill_levels_rejected(client):
    payload = minimal_profile() | {
        "skills": [
            {"name": "Drawing", "possession": "has_skill", "proficiency": "beginner"},
            {"name": " drawing ", "possession": "has_skill", "proficiency": "advanced"},
        ]
    }
    response = client.post("/profiles/validate", json=payload)
    assert response.status_code == 422
    assert "conflicting" in response.text


def test_list_bounds_and_blank_entries(client):
    for subjects in [["Subject"] * 51, [" "]]:
        response = client.post(
            "/profiles/validate", json=minimal_profile() | {"subjects": subjects}
        )
        assert response.status_code == 422


def test_preference_deduplication():
    profile = StudentProfile(**minimal_profile(), preferences={"locations": [" Pune ", "pune"]})
    assert profile.preferences.locations == ["Pune"]


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_allowed_browser_origins(client, origin):
    response = client.options(
        "/profiles/validate",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    response = client.post("/profiles/validate", json=minimal_profile(), headers={"Origin": origin})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers


def test_unapproved_browser_origin(client):
    response = client.options(
        "/profiles/validate",
        headers={
            "Origin": "https://unapproved.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_paths_independent_of_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    # Disabling the dotenv file does not disable inherited process settings.
    for key in list(os.environ):
        if key.lower() in {"profile_db_path", "chroma_path"}:
            monkeypatch.delenv(key)
    settings = Settings(_env_file=None)
    assert settings.profile_db_path == PROJECT_ROOT / "storage/profiles.sqlite3"
    assert settings.chroma_path == PROJECT_ROOT / "storage/chroma"
    monkeypatch.setenv("PROFILE_DB_PATH", "overridden/test.db")
    assert Settings(_env_file=None).profile_db_path == PROJECT_ROOT / "overridden/test.db"
    settings = Settings(_env_file=None, profile_db_path="custom/test.sqlite3")
    assert settings.profile_db_path == PROJECT_ROOT / "custom/test.sqlite3"


@pytest.mark.parametrize("origin", ["*", "https://*.example", "http://localhost:5173/path"])
def test_wildcard_or_path_origins_rejected(origin):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, allowed_origins=[origin])


def test_feedback_rating_contract():
    with pytest.raises(ValidationError):
        Feedback(recommendation_id="example", career_id="example", rating=6, relevance="unsure")


@pytest.mark.parametrize("possession", ["has_skill", "does_not_have_skill", "unknown"])
@pytest.mark.parametrize("proficiency", [None, "unknown", "beginner", "intermediate", "advanced"])
def test_skill_possession_and_optional_proficiency(client, possession, proficiency):
    # None here means omitted input, not explicit JSON null.
    skill = {"name": " First   aid ", "possession": possession}
    if proficiency is not None:
        skill["proficiency"] = proficiency
    response = client.post("/profiles/validate", json={"skills": [skill]})
    allowed = possession == "has_skill" or proficiency in (None, "unknown")
    assert response.status_code == (200 if allowed else 422)
    if allowed:
        result = response.json()["profile"]["skills"]
        assert result == [
            {
                "name": "First aid",
                "possession": possession,
                "proficiency": proficiency or "unknown",
                "source": "self_reported",
            }
        ]
    else:
        detail = response.json()["detail"][0]
        assert detail["loc"] == ["body", "skills", 0]
        assert "Choose has_skill" in detail["msg"]
        assert "input" not in detail


@pytest.mark.parametrize("possession", ["present", "absent", "no", False, None])
def test_ambiguous_skill_possession_is_not_coerced(client, possession):
    response = client.post(
        "/profiles/validate", json={"skills": [{"name": "Drawing", "possession": possession}]}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("proficiency", ["beginner", "intermediate", "advanced"])
def test_old_rated_skill_requires_explicit_possession(client, proficiency):
    response = client.post(
        "/profiles/validate", json={"skills": [{"name": "Drawing", "proficiency": proficiency}]}
    )
    assert response.status_code == 422
    assert "rating alone" in response.text


@pytest.mark.parametrize("field", ["possession", "proficiency"])
def test_skill_enum_values_reject_explicit_null(client, field):
    response = client.post(
        "/profiles/validate", json={"skills": [{"name": "Drawing", field: None}]}
    )
    assert response.status_code == 422


@pytest.mark.parametrize("state", ["has_skill", "does_not_have_skill", "unknown"])
def test_skill_deduplication_preserves_assertions(client, state):
    profile = {
        "skills": [
            {"name": "Drawing", "possession": state},
            {"name": " drawing ", "possession": state},
        ]
    }
    response = client.post("/profiles/validate", json=profile)
    assert response.status_code == 200
    assert len(response.json()["profile"]["skills"]) == 1
    profile["skills"][1]["possession"] = "unknown" if state != "unknown" else "does_not_have_skill"
    response = client.post("/profiles/validate", json=profile)
    assert response.status_code == 422
    assert "conflicting possession" in response.text


@pytest.mark.parametrize("field", ["willing_to_relocate", "further_study"])
@pytest.mark.parametrize("value", [True, False, None])
def test_preference_answers_are_not_conflated(client, field, value):
    response = client.post("/profiles/validate", json={"preferences": {field: value}})
    assert response.status_code == 200
    assert response.json()["profile"]["preferences"][field] is value


@pytest.mark.parametrize("field", ["subjects", "interests", "preferred_activities", "goals"])
def test_optional_exploration_lists_stay_separate(client, field):
    response = client.post(
        "/profiles/validate", json={field: [" Hands-on   projects ", "hands-on projects"]}
    )
    assert response.status_code == 200
    profile = response.json()["profile"]
    assert profile[field] == ["Hands-on projects"]
    for other in {"subjects", "interests", "preferred_activities", "goals"} - {field}:
        assert profile[other] == []
    assert profile["skills"] == []
    for invalid in [[" "], ["entry"] * 51, ["x" * 121]]:
        assert client.post("/profiles/validate", json={field: invalid}).status_code == 422


def test_jurisdiction_is_a_student_choice_not_inferred_geography(client):
    for jurisdiction, expected in [
        (None, None),
        ("  India ", "India"),
        (" New   Zealand ", "New Zealand"),
    ]:
        response = client.post(
            "/profiles/validate",
            json={
                "preferences": {
                    "locations": ["Pune"],
                    "target_jurisdiction": jurisdiction,
                }
            },
        )
        assert response.status_code == 200
        assert response.json()["profile"]["preferences"]["target_jurisdiction"] == expected
    response = client.post("/profiles/validate", json={"preferences": {"locations": ["Pune"]}})
    assert response.json()["profile"]["preferences"]["target_jurisdiction"] is None
    for invalid in [" ", 12, "x" * 121]:
        assert (
            client.post(
                "/profiles/validate",
                json={
                    "preferences": {
                        "target_jurisdiction": invalid,
                    }
                },
            ).status_code
            == 422
        )


def test_partial_education_and_explicit_stage(client):
    response = client.post("/profiles/validate", json={"education": {"field_of_study": " Arts "}})
    assert response.json()["profile"]["education"] == {
        "level": None,
        "field_of_study": "Arts",
        "stage": "unknown",
    }
    for stage in ["studying", "completed", "exploring", "unknown"]:
        response = client.post("/profiles/validate", json={"education": {"stage": stage}})
        assert response.status_code == 200
        assert response.json()["profile"]["education"]["stage"] == stage
    assert client.post("/profiles/validate", json={"education": {"stage": None}}).status_code == 422


def test_old_unknown_skill_and_literal_undecided_remain_uninterpreted(client):
    response = client.post(
        "/profiles/validate",
        json={
            "education": {"level": "Bachelor's", "field_of_study": "Undecided"},
            "skills": [{"name": "Painting", "proficiency": "unknown"}],
        },
    )
    assert response.status_code == 200
    profile = response.json()["profile"]
    assert profile["education"]["field_of_study"] == "Undecided"
    assert profile["education"]["stage"] == "unknown"
    assert profile["skills"][0]["possession"] == "unknown"


def test_inspection_origin(client):
    response = client.post(
        "/recommendations/skills/inspect",
        headers={"Origin": "https://example.org"},
        json=minimal_profile(),
    )
    assert response.status_code == 403
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("method", ["preview", "graph", "guidance", "learned"])
def test_retired_methods_are_not_registered(client, method):
    assert client.post(f"/recommendations/{method}", json={}).status_code == 404


def test_readiness_distinguishes_ranking_and_optional_assets(client, monkeypatch):
    from types import SimpleNamespace

    from backend.app.repositories.catalogue import CatalogueUnavailable
    from backend.app.services import context_graph, embeddings, retrieval
    from backend.app.services.ranking import ModelUnavailable, inference

    def missing():
        raise CatalogueUnavailable("catalogue_missing")

    repo = client.app.state.catalogue
    monkeypatch.setattr(repo, "snapshot", missing)
    response = client.get("/ready")
    assert response.status_code == 503
    assert not any(response.json().values())
    assert response.headers["cache-control"] == "no-store"

    snapshot = SimpleNamespace(generation="fixture")
    monkeypatch.setattr(repo, "snapshot", lambda: snapshot)

    def unavailable(generation):
        assert generation == snapshot.generation
        raise ModelUnavailable

    def no_encoder():
        raise embeddings.EmbeddingsUnavailable

    monkeypatch.setattr(context_graph, "graph", dict)
    monkeypatch.setattr(inference, "bundle", unavailable)
    monkeypatch.setattr(embeddings, "local_encoder", no_encoder)
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["catalogue"] and not response.json()["model"]
    monkeypatch.setattr(inference, "bundle", lambda generation: object())
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {
        "catalogue": True,
        "model": True,
        "context_graph": True,
        "evidence_index": False,
        "encoder": False,
    }
    monkeypatch.setattr(retrieval, "open_index", lambda snap, path: object())
    monkeypatch.setattr(embeddings, "local_encoder", object)
    assert all(client.get("/ready").json().values())


@pytest.mark.parametrize("corrupt", [False, True], ids=["missing", "corrupt"])
def test_ranking_needs_context_graph(client, monkeypatch, tmp_path, corrupt):
    import gzip
    from types import SimpleNamespace

    from backend.app.services import context_graph, embeddings, retrieval
    from backend.app.services.ranking import inference

    snapshot = SimpleNamespace(generation=context_graph.GEN)
    monkeypatch.setattr(client.app.state.catalogue, "snapshot", lambda: snapshot)
    monkeypatch.setattr(inference, "bundle", lambda generation: object())
    monkeypatch.setattr(retrieval, "open_index", lambda snap, path: object())
    monkeypatch.setattr(embeddings, "local_encoder", object)
    path = tmp_path / "context.json.gz"
    monkeypatch.setattr(context_graph, "FILE", path)
    if corrupt:
        path.write_bytes(gzip.compress(b"{}"))
    try:
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {
            "catalogue": True,
            "model": True,
            "context_graph": False,
            "evidence_index": True,
            "encoder": True,
        }
        assert client.get("/health").status_code == 200
    finally:
        path.unlink(missing_ok=True)
