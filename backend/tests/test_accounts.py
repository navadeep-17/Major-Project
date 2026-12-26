"""Temporary databases, generated test passphrases and reviewed non-personal fixtures."""

import sqlite3
from secrets import token_urlsafe
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.repositories import student
from backend.app.schemas.learning import Roadmap
from backend.app.services import resource_matcher as matcher
from backend.tests import test_recommendations
from backend.tests.test_careers import publish

ranked_catalogue = test_recommendations.ranked_catalogue
records = test_recommendations.records
catalogue = test_recommendations.catalogue
APP_HEADERS = {"X-Student-Request": "1", "Origin": "http://localhost:5173"}


@pytest.fixture
def settings(tmp_path, catalogue, monkeypatch):
    publish(tmp_path / "catalogue", catalogue)
    local = tmp_path / "resources.json"
    course = next(
        r
        for r in matcher.RESOURCES.validate_json(matcher.REVIEWED.read_bytes())
        if r.id == "engl101"
    )
    course.skill_ids = ["2.A.1.a"]
    course.verified_at = course.reviewed_at = matcher.utc_now()
    local.write_bytes(matcher.RESOURCES.dump_json([course]))
    monkeypatch.setattr(matcher, "LOCAL", local)
    return Settings(
        _env_file=None,
        profile_db_path=tmp_path / "students.sqlite3",
        catalogue_path=tmp_path / "catalogue",
    )


def new_client(settings):
    return TestClient(create_app(settings), base_url="https://testserver", headers=APP_HEADERS)


@pytest.fixture
def client(settings):
    with new_client(settings) as c:
        yield c


@pytest.fixture
def credentials():
    return {"username": "student-A", "password": token_urlsafe(24)}


def sign_in(c, creds, path="register"):
    response = c.post("/account/" + path, json=creds)
    assert response.is_success
    session = c.get("/account/session").json()
    c.headers["X-CSRF-Token"] = session["csrf"]
    assert session["username"] == creds["username"].lower()
    assert "password" not in session
    return response


def enable(c):
    assert c.post("/account/consent", json={"enabled": True}).is_success


def dashboard(c):
    response = c.get("/account/dashboard")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    return response.json()


def save_plan(c):
    body = {"objective_ids": ["2.A.1.a"]}
    result = c.post("/careers/19-0000.00/roadmap", json=body).json()
    data = {"inputs": body, "plan": result}
    assert c.post("/account/roadmap", json=data).is_success
    item = dashboard(c)["items"][0]
    assert item["completed"] == 0 and not item["outdated"]
    return item["id"], data


def test_registration_login_cookie_and_revocation(client, settings, credentials, caplog):
    response = sign_in(client, credentials)
    cookie = response.headers["set-cookie"].lower()
    for attr in ["httponly", "secure", "samesite=strict", "path=/account", "max-age="]:
        assert attr in cookie
    token = client.cookies["career_session"]
    with student.transaction(settings.profile_db_path) as db:
        assert (
            db.execute("SELECT password_hash FROM students").fetchone()[0].startswith("$argon2id$")
        )
        assert db.execute("SELECT digest FROM sessions").fetchone()[0] == student.digest(token)
    assert (
        client.post("/account/register", json=credentials | {"username": "STUDENT-A"}).status_code
        == 409
    )
    assert (
        client.post("/account/login", json=credentials | {"password": token_urlsafe()}).status_code
        == 401
    )
    assert client.post("/account/logout").is_success
    assert client.get("/account/dashboard").status_code == 401
    client.cookies.set("career_session", token)
    assert client.get("/account/session").status_code == 401
    client.cookies.clear()
    sign_in(client, credentials, "login")
    assert client.cookies["career_session"] != token
    assert token not in caplog.text and credentials["password"] not in caplog.text


@pytest.mark.parametrize("field", ["expires", "idle_until"])
def test_session_expiry(client, credentials, settings, field):
    sign_in(client, credentials)
    with student.transaction(settings.profile_db_path) as db:
        db.execute(f"UPDATE sessions SET {field}=0")
    assert client.get("/account/dashboard").status_code == 401
    assert client.post("/account/consent", json={"enabled": True}).status_code == 401


def test_csrf_cors_and_privacy(client, credentials, settings):
    assert client.get("/account/session").json() is None
    assert not settings.profile_db_path.exists()
    assert (
        client.post(
            "/account/register", headers={"Origin": "https://untrusted.invalid"}, json=credentials
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/account/register", headers={"X-Student-Request": ""}, json=credentials
        ).status_code
        == 403
    )
    assert client.get("/account/dashboard").status_code == 401
    assert client.post("/profiles/validate", json={}).status_code == 200
    assert not settings.profile_db_path.exists()
    sign_in(client, credentials)
    assert client.get("/account/session").headers["access-control-allow-credentials"] == "true"
    for headers in [{"X-CSRF-Token": ""}, {"X-CSRF-Token": "wrong"}, {"Origin": "null"}]:
        assert (
            client.post("/account/consent", json={"enabled": True}, headers=headers).status_code
            == 403
        )
    assert client.post("/account/profile", json={}).status_code == 403
    assert client.post("/account/consent", json={"enabled": 1}).status_code == 422


@pytest.mark.parametrize(
    "bad",
    [
        {"username": "bad user"},
        {"username": "ab"},
        {"password": "too short"},
        {"password": " " * 20},
        {"password": "p" * 129},
        {"owner": 2},
    ],
)
def test_registration_validation(client, credentials, bad):
    response = client.post("/account/register", json=credentials | bad)
    assert response.status_code == 422 and credentials["password"] not in response.text


def test_rate_limit(client, settings, credentials, monkeypatch):
    monkeypatch.setattr(student, "time", SimpleNamespace(time=lambda: 123456789))
    for _ in range(12):
        student.throttle(settings.profile_db_path, "testclient")
    assert client.post("/account/login", json=credentials).status_code == 429
    assert client.post("/profiles/validate", json={}).status_code == 200


def test_plan_with_only_practice_can_be_saved(client, credentials, monkeypatch):
    sign_in(client, credentials)
    enable(client)
    body = {"objective_ids": ["2.A.1.a"]}
    plan = client.post("/careers/19-0000.00/roadmap", json=body).json()
    bare = plan | dict(steps=[])
    goal = bare["objectives"][0] = plan["objectives"][0] | dict(resource_id=None)

    def attempt():
        result = Roadmap.model_validate(bare)
        monkeypatch.setattr("backend.app.routes.accounts.roadmap", lambda *args: result)
        return client.post("/account/roadmap", json=dict(inputs=body, plan=bare)).status_code

    goal["practice"] = None
    assert attempt() == 409
    goal["practice"] = dict(
        text="Try it.",
        task="Record results.",
        reference=dict(
            source_file="Task Statements.txt",
            source_field="Task",
            source_row=2,
            element_id="Task:1",
            scale_id=None,
            value=None,
            date=None,
        ),
        basis="leading_task",
    )
    assert attempt() == 200
    assert dashboard(client)["items"][0]["outdated"] is False


def test_persistence_progress_and_withdrawal(client, settings, credentials):
    sign_in(client, credentials)
    enable(client)
    profile = {
        "skills": [{"name": "Writing", "possession": "does_not_have_skill"}],
        "preferences": {"further_study": False},
        "subjects": ["Ecology"],
    }
    assert client.post("/account/profile", json=profile).is_success
    item, body = save_plan(client)
    body["plan"]["steps"][0]["resource"]["milestone"] = "changed"
    assert client.post("/account/roadmap", json=body).status_code == 409
    progress = dict(item=item, resource="engl101", state="in_progress", milestone=False)
    assert client.post("/account/progress", json=progress).is_success
    assert dashboard(client)["items"][0]["completed"] == 0
    assert client.post("/account/progress", json=progress | {"state": "invalid"}).status_code == 422
    assert (
        client.post("/account/progress", json=progress | {"resource": "unknown"}).status_code == 404
    )
    assert client.post(
        "/account/progress", json=progress | dict(state="completed", milestone=True)
    ).is_success
    assert client.post("/account/logout").is_success
    with new_client(settings) as other:
        sign_in(other, credentials, "login")
        data = dashboard(other)
        assert data["profile"]["preferences"]["further_study"] is False
        assert data["profile"]["skills"][0]["possession"] == "does_not_have_skill"
        saved = data["items"][0]
        assert saved["completed"] == 1 and saved["progress"][0]["milestone"] == 1
        matcher.LOCAL.write_text("[]", encoding="utf-8")
        assert dashboard(other)["items"][0]["outdated"]
        assert other.post("/account/consent", json={"enabled": False}).is_success
        assert dashboard(other) == {"items": [], "profile": None}
        assert other.post("/account/profile", json=profile).status_code == 403


def test_ownership_and_account_deletion(client, credentials, settings):
    sign_in(client, credentials)
    enable(client)
    item, _ = save_plan(client)
    assert client.post("/account/profile", json={"skills": [{"name": "Writing"}]}).is_success
    feedback = dict(item=item, target="roadmap", rating=4, evaluation_consent=True)
    assert client.post("/account/feedback", json=feedback).is_success
    with new_client(settings) as other:
        sign_in(other, credentials | {"username": "student-B"})
        enable(other)
        assert dashboard(other) == {"profile": None, "items": []}
        for path, body in [
            ("remove", {"item": item}),
            ("feedback", feedback),
            ("progress", dict(item=item, state="completed", resource="engl101", milestone=True)),
        ]:
            assert other.post("/account/" + path, json=body).status_code == 404
        assert client.post("/account/delete", json={"password": token_urlsafe()}).status_code == 403
        assert client.post("/account/delete", json={"password": credentials["password"]}).is_success
        assert client.get("/account/dashboard").status_code == 401
        assert dashboard(other) == {"profile": None, "items": []}
    with student.transaction(settings.profile_db_path) as db:
        for table in ["profiles", "preferences", "skills", "progress", "feedback", "saved"]:
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_history_and_opt_in_feedback(client, settings, credentials, ranked_catalogue):
    sign_in(client, credentials)
    enable(client)
    profile = {"interests": ["agriculture"]}
    preview = client.post("/recommendations/skills", json=profile).json()
    body = dict(
        occupation_id="19-0000.00",
        generation=preview["generation"],
        profile=profile,
        strategy="skills_joint",
    )
    assert (
        client.post("/account/recommendation", json=body | {"generation": "old"}).status_code == 409
    )
    assert client.post("/account/recommendation", json=body | {"rank": 1}).status_code == 422
    assert client.post("/account/recommendation", json=body).is_success
    result = dashboard(client)["items"][0]
    assert result["payload"]["rank"] == 1 and result["version"] == preview["method"]
    for _ in range(2):
        assert client.post("/account/bookmark", json={"occupation_id": "19-0000.00"}).is_success
    assert len(dashboard(client)["items"]) == 2
    for target in ("recommendation", "explanation"):
        data = dict(target=target, item=result["id"], rating=4, evaluation_consent=False)
        assert client.post("/account/feedback", json=data).status_code == 403
        data["evaluation_consent"] = True
        assert client.post("/account/feedback", json=data | {"rating": 6}).status_code == 422
        assert client.post("/account/feedback", json=data).is_success
    with student.transaction(settings.profile_db_path) as db:
        for row in db.execute("SELECT * FROM feedback"):
            assert row["version"] == preview["method"] and row["strategy"] == "skills_joint"
    assert client.post("/account/feedback/withdraw").is_success
    assert dashboard(client)["items"][1]["ratings"] == {}


def test_migration_and_rollback(settings):
    path = settings.profile_db_path
    with sqlite3.connect(path) as db:
        db.executescript(student.MIGRATIONS[0])
        db.execute("PRAGMA user_version=1")
    db.close()
    with pytest.raises(sqlite3.IntegrityError), student.transaction(path) as db:
        db.execute("INSERT INTO students VALUES(1,'test','unused',0)")
        db.execute("INSERT INTO preferences VALUES(999,'{}')")
    with student.transaction(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == len(student.MIGRATIONS)
        assert db.execute("SELECT count(*) FROM students").fetchone()[0] == 0


def test_unavailable_storage_keeps_exploration_open(client, settings, credentials):
    settings.profile_db_path.write_bytes(b"unsupported database format")
    response = client.post("/account/register", json=credentials)
    assert response.status_code == 503
    assert str(settings.profile_db_path) not in response.text
    assert client.post("/profiles/validate", json={}).is_success


def test_profile_update_and_new_consent(client, credentials):
    sign_in(client, credentials)
    enable(client)
    assert client.post("/account/profile", json={"skills": [{"name": "Writing"}]}).is_success
    assert dashboard(client)["profile"]["skills"][0]["possession"] == "unknown"
    assert client.post("/account/profile", json={"goals": ["Explore"]}).is_success
    profile = dashboard(client)["profile"]
    assert not profile["skills"] and profile["goals"] == ["Explore"]
    assert client.post("/account/consent", json={"enabled": False}).is_success
    enable(client)
    assert dashboard(client)["profile"] is None


def test_reject_historical_save(client, credentials):
    sign_in(client, credentials)
    enable(client)
    assert (
        client.post(
            "/account/recommendation",
            json=dict(profile={}, occupation_id="19-0000.00", generation="old", strategy="graph"),
        ).status_code
        == 422
    )


def test_resume_claim_requires_explicit_owner_save(client, credentials, settings):
    profile = {
        "skills": [
            {
                "name": "Writing",
                "source": "resume_self_reported",
                "possession": "has_skill",
                "canonical_element_id": "2.A.1.a",
            }
        ],
        "projects": ["Print layout"],
        "certifications": ["Design workshop"],
    }
    checked = client.post("/profiles/validate", json=profile).json()["profile"]
    assert client.post("/account/profile", json=checked).status_code in {401, 403}
    sign_in(client, credentials)
    assert client.post("/account/profile", json=checked).status_code == 403
    enable(client)
    assert dashboard(client)["profile"] is None
    assert client.post("/account/profile", json=checked).is_success
    assert dashboard(client)["profile"] == checked
    with new_client(settings) as other:
        sign_in(other, credentials | {"username": "OtherStudent"})
        assert dashboard(other)["profile"] is None
    assert client.post("/account/consent", json={"enabled": False}).is_success
    assert dashboard(client)["profile"] is None


@pytest.mark.parametrize("path", ["register", "login"])
def test_half_a_surrogate_pair_is_refused(client, path):
    body = b'{"username": "student-A", "password": "\\ud800' + b"p" * 20 + b'"}'
    headers = {"content-type": "application/json"}
    assert client.post(f"/account/{path}", content=body, headers=headers).status_code == 422
