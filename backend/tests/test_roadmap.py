"""Offline policy checks. Mutated metadata exists only in isolated test objects."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from backend.app.schemas.learning import Preferences, Resource
from backend.app.services import resource_matcher as matcher
from backend.tests import test_careers
from scripts import import_resources

records = test_careers.records
client = test_careers.client
URL = "/careers/11-0000.00/roadmap"
SKILL = "2.A.1.a"
NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)


@pytest.fixture
def rows():
    items = matcher.RESOURCES.validate_json(matcher.REVIEWED.read_bytes())
    return {r.id: r.model_copy(update={"reviewed_at": NOW, "verified_at": NOW}) for r in items}


@pytest.fixture
def local(rows, monkeypatch, tmp_path):
    path = tmp_path / "active.json"
    monkeypatch.setattr(matcher, "LOCAL", path)
    monkeypatch.setattr(matcher, "utc_now", lambda: NOW)
    item = rows["engl101"].model_copy(update={"skill_ids": [SKILL]})
    path.write_bytes(matcher.RESOURCES.dump_json([item]))
    return path


def profile(possession):
    return {"profile": {"skills": [{"name": "Fixture essential skill", "possession": possession}]}}


@pytest.mark.parametrize(
    "body", [{}, profile("unknown"), profile("has_skill"), {"objective_ids": []}]
)
def test_no_implicit_objective(client, body):
    response = client.post(URL, json=body)
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["status"] == "insufficient_information"
    assert not data["steps"] and not data["persisted"] and data["total_hours"] is None


def test_personal_goal_preserves_unknown(client, local):
    data = client.post(URL, json={"objective_ids": [SKILL]}).json()
    (objective,) = data["objectives"]
    assert objective["basis"] == "student_choice"
    assert objective["skill"]["status"] == "unknown"
    assert objective["skill"]["evidence"]["source_row"] == 2
    assert data["steps"][0]["resource"]["verified_at"]
    assert data["timing"] == "unknown" and data["steps"][0]["end_week"] is None


@pytest.mark.parametrize("weeks,expect", [(4, "within_target"), (3, "over_target")])
def test_reported_priorities(client, local, weeks, expect):
    body = profile("does_not_have_skill") | {
        "preferences": {"weekly_hours": 11, "target_weeks": weeks, "budget_inr": 0}
    }
    data = client.post(URL, json=body).json()
    assert data == client.post(URL, json=body).json()
    assert data["status"] == "ready" and data["timing"] == expect
    assert data["objectives"][0]["basis"] == "reported_need"
    assert data["total_hours"] == 40 and data["total_cost_inr"] == 0
    assert data["steps"][0]["end_week"] == 4
    assert client.post(URL, json=body | {"objective_ids": []}).json()["steps"] == []


def test_unavailable_and_no_observations(client, local, records):
    local.write_text("broken", encoding="utf-8")
    data = client.post(URL, json=profile("does_not_have_skill")).json()
    assert data["status"] == "unavailable" and not data["steps"]
    url = f"/careers/{records[1]['occupation_id']}/roadmap"
    assert client.post(url, json={}).json()["status"] == "insufficient_evidence"


@pytest.mark.parametrize(
    "prefs",
    [
        {"weekly_hours": 0},
        {"weekly_hours": True},
        {"weekly_hours": 169},
        {"target_weeks": -1},
        {"target_weeks": 1.5},
        {"budget_inr": -1},
        {"budget_inr": "0"},
        {"preferred_types": ["fake"]},
        {"profile": "hidden"},
    ],
)
def test_invalid_preferences(client, prefs):
    assert client.post(URL, json={"preferences": prefs}).status_code == 422


def test_bad_requests(client):
    assert client.post(URL, json={"objective_ids": [SKILL, SKILL]}).status_code == 422
    assert client.post(URL, json={"objective_ids": ["xyz"]}).status_code == 422
    assert client.post(URL, json={"generation": "old"}).status_code == 409
    assert client.post("/careers/00-0000.00/roadmap", json={}).status_code == 404


def test_order_deduplication_and_unknown_time(rows):
    skill = rows["mit-data"].skill_ids[0]
    key, chain, issue = matcher.match(skill, rows, {}, Preferences(), NOW)
    assert key == "mit-data" and not issue
    assert [r.id for r in chain] == ["mit-python", "mit-data"]
    selected = {r.id: r for r in chain}
    assert matcher.match(skill, rows, selected, Preferences(), NOW)[1] == []


def test_preference_and_time_fit(rows):
    skill = "2.A.1.c"
    prefs = Preferences(preferred_types=["course"])
    assert matcher.match(skill, rows, {}, prefs, NOW)[0] == "engl101"
    prefs = Preferences(preferred_types=["course"], target_weeks=2, weekly_hours=1)
    assert matcher.match(skill, rows, {}, prefs, NOW)[0] == "google-writing"


@pytest.mark.parametrize("cost", [None, 1])
def test_budget_on_whole_chain(rows, cost):
    rows["mit-python"].cost_inr = cost
    assert matcher.match("2.B.2.i", rows, {}, Preferences(budget_inr=0), NOW)[0] is None
    assert matcher.match("2.B.2.i", rows, {}, Preferences(), NOW)[0] == "mit-data"


@pytest.mark.parametrize(
    "change",
    [
        {"verified_at": None},
        {"verified_at": NOW - timedelta(days=91)},
        {"reviewed_at": NOW - timedelta(days=366), "verified_at": NOW - timedelta(days=366)},
        {"reviewed_at": NOW - timedelta(days=366)},
        {"verified_at": NOW + timedelta(days=1)},
    ],
)
def test_unavailable_prerequisites(rows, change):
    rows["mit-python"] = rows["mit-python"].model_copy(update=change)
    key, chain, reason = matcher.match("2.B.2.i", rows, {}, Preferences(), NOW)
    assert not key and chain == [] and "Unavailable" in reason


def test_cycles_and_missing_links(rows):
    rows["mit-python"].requires = ["mit-data"]
    assert "cycle" in matcher.match("2.B.2.i", rows, {}, Preferences(), NOW)[2]
    del rows["mit-python"]
    assert "Missing" in matcher.match("2.B.2.i", rows, {}, Preferences(), NOW)[2]


def test_catalogue_integrity(local, rows):
    row = rows["engl101"]
    local.write_bytes(matcher.RESOURCES.dump_json([row, row]))
    assert len(matcher.load_catalogue(local, {"2.A.1.c"})) == 1
    with pytest.raises(ValueError):
        matcher.load_catalogue(local, set())
    for update in [{"id": "alternative"}, {"hours": 1}]:
        local.write_bytes(matcher.RESOURCES.dump_json([row, row.model_copy(update=update)]))
        with pytest.raises(ValueError):
            matcher.load_catalogue(local, {"2.A.1.c"})
    for url in ["http://learn.saylor.org", "https://learn.saylor.org@localhost/test"]:
        with pytest.raises(ValidationError):
            Resource.model_validate(row.model_dump() | {"url": url})


def test_verifier_rejects_wrong_page_and_network_failure(monkeypatch, rows):
    opener = MagicMock()
    monkeypatch.setattr(import_resources, "build_opener", lambda *_: opener)
    response = opener.open.return_value.__enter__.return_value
    response.status = 200
    response.headers.get_content_type.return_value = "text/html"
    response.read.return_value = b"<title>Sign in</title>"
    assert not import_resources.verify(rows["engl101"])
    response.read.return_value = (
        b"<title>English Composition I</title>Time: 40 hours Free Certificate"
    )
    assert import_resources.verify(rows["engl101"])
    opener.open.side_effect = TimeoutError
    assert import_resources.verify(rows["engl101"]) is None


def test_import_disables_failed_links(local, tmp_path, monkeypatch):
    snapshot = SimpleNamespace(skill_concepts=[SimpleNamespace(element_id=SKILL)])
    target = tmp_path / "published.json"
    monkeypatch.setattr(import_resources, "verify", lambda row: False)
    assert not import_resources.ingest(local, target, snapshot)
    assert matcher.load_catalogue(target, {SKILL})["engl101"].verified_at is None


def test_link_check_without_a_connection_changes_nothing(local, tmp_path, monkeypatch):
    snapshot = SimpleNamespace(skill_concepts=[SimpleNamespace(element_id=SKILL)])
    target = tmp_path / "published.json"
    target.write_bytes(b"before")
    monkeypatch.setattr(import_resources, "verify", lambda row: None)
    with pytest.raises(SystemExit, match="nothing was changed"):
        import_resources.ingest(local, target, snapshot)
    assert target.read_bytes() == b"before"


def test_partial_and_unknown_estimates(client, local, records, tmp_path):
    row = matcher.RESOURCES.validate_json(local.read_bytes())[0]
    row.hours = None
    row.cost_inr = None
    local.write_bytes(matcher.RESOURCES.dump_json([row]))
    records[0]["transferable_skills"][0].update(scale_id="IM", value=4.5)
    test_careers.publish(tmp_path, records)
    body = {
        "objective_ids": [SKILL, "2.B.1.a"],
        "preferences": {"weekly_hours": 4, "target_weeks": 2},
    }
    data = client.post(URL, json=body).json()
    assert data["status"] == "partial"
    assert data["objectives"][0]["issue"] and data["objectives"][1]["resource_id"] == row.id
    assert data["steps"][0]["end_week"] is None
    assert data["total_cost_inr"] is None and data["total_hours"] is None
    assert data["timing"] == "unknown"


def test_import_rejects_cycle_before_publish(local, tmp_path):
    row = matcher.RESOURCES.validate_json(local.read_bytes())[0]
    row.requires = [row.id]
    row.prerequisites = "Cycle test"
    local.write_bytes(matcher.RESOURCES.dump_json([row]))
    snapshot = SimpleNamespace(skill_concepts=[SimpleNamespace(element_id=SKILL)])
    target = tmp_path / "prior.json"
    target.write_bytes(b"prior")
    with pytest.raises(ValueError, match="prerequisite"):
        import_resources.ingest(local, target, snapshot)
    assert target.read_bytes() == b"prior"


def test_total_budget_counts_each_course_once(rows):
    first = rows["engl101"]
    first.cost_inr = 10
    second = rows["comm101"]
    second.cost_inr = 10
    selected = {first.id: first}
    assert matcher.match("2.A.1.d", rows, selected, Preferences(budget_inr=19), NOW)[0] is None
    assert matcher.match("2.A.1.d", rows, selected, Preferences(budget_inr=20), NOW)[0] == second.id
    assert matcher.match("2.A.1.c", rows, selected, Preferences(budget_inr=10), NOW)[1] == []


def test_old_review_is_offered_last_and_flagged(rows, client, local):
    """Every review once expired on the same day, which would have emptied every plan."""
    old = {"reviewed_at": NOW - timedelta(days=91), "verified_at": NOW - timedelta(days=91)}
    assert matcher.match("2.A.1.c", rows, {}, Preferences(), NOW)[0] == "google-writing"
    rows["google-writing"] = rows["google-writing"].model_copy(update=old)
    assert matcher.match("2.A.1.c", rows, {}, Preferences(), NOW)[0] == "engl101"
    row = matcher.RESOURCES.validate_json(local.read_bytes())[0].model_copy(update=old)
    local.write_bytes(matcher.RESOURCES.dump_json([row]))
    data = client.post(URL, json={"objective_ids": [SKILL]}).json()
    assert data["status"] == "ready" and data["steps"][0]["needs_recheck"]
    assert "over 90 days ago" in data["message"]


def test_reviewed_resources_are_usable_on_the_review_date():
    items = matcher.RESOURCES.validate_json(matcher.REVIEWED.read_bytes())
    last = max(r.verified_at for r in items)
    assert all(matcher.is_current(r, last) and not matcher.needs_recheck(r, last) for r in items)
    by_id = {r.id: r for r in items}
    for row in items:
        assert matcher.dependency_order(by_id, row.id)[-1] == row.id


def test_reported_prerequisite_is_left_out(rows):
    (css,) = rows["mdn-css"].skill_ids
    html = frozenset(rows["mdn-html"].skill_ids)
    chain = matcher.match(css, rows, {}, Preferences(), NOW)[1]
    assert [r.id for r in chain] == ["mdn-html", "mdn-css"]
    chain = matcher.match(css, rows, {}, Preferences(), NOW, known=html)[1]
    assert [r.id for r in chain] == ["mdn-css"]
    # Knowing the goal itself never removes the resource the student asked for.
    known = frozenset(rows["mdn-css"].skill_ids)
    assert matcher.match(css, rows, {}, Preferences(), NOW, known=known)[0] == "mdn-css"


def test_resource_choice_follows_other_goals_then_career_tools(rows):
    def pick(**extra):
        return matcher.match("2.B.3.e", rows, {}, Preferences(), NOW, **extra)[0]

    java = next(i for i in rows["cs101"].skill_ids if i.startswith("sw:"))
    python = next(i for i in rows["cs105"].skill_ids if i.startswith("sw:"))
    assert pick() == "cs107"  # The shortest published time.
    assert pick(tools={python: 1, java: 2}) == "cs105"
    assert pick(tools={python: 1, java: 2}, goals={java}) == "cs101"


def published_task(number, text, core=True):
    from backend.app.repositories.occupation_facts import OccupationFact
    from backend.app.services.career_tasks import CareerTask

    fact = OccupationFact(
        text=text,
        source_field="tasks.statement",
        source_file="Task Statements.txt",
        source_row=number,
        element_id=f"Task:{number}",
        date=None,
        scale_id=None,
        value=None,
        points=0,
        words=frozenset(),
    )
    return CareerTask(fact, None, core, frozenset())


def test_practice_step_without_resource_or_index(client, local, monkeypatch):
    from backend.app.services import learning_plan

    tasks = [published_task(11, "Fixture leading task."), published_task(12, "Fixture second.")]
    monkeypatch.setattr(learning_plan, "career_tasks", lambda *_: tasks)
    local.write_text("[]", encoding="utf-8")
    data = client.post(URL, json={"objective_ids": [SKILL]}).json()
    assert data["status"] == "unavailable" and not data["steps"]
    assert "practice steps" in data["message"]
    (objective,) = data["objectives"]
    practice = objective["practice"]
    assert objective["resource_id"] is None and practice["basis"] == "leading_task"
    assert practice["task"] == "Fixture leading task."
    assert "one of the career's core tasks" in practice["text"]
    # Some careers have no core task, so the step must not call this one a main task.
    tasks[:] = [published_task(11, "Fixture leading task.", core=False)]
    data = client.post(URL, json={"objective_ids": [SKILL]}).json()
    assert "one of the tasks O*NET lists" in data["objectives"][0]["practice"]["text"]
    assert practice["reference"]["source_file"] == "Task Statements.txt"
    assert practice["reference"]["source_row"] == 11
    assert "does not link" in practice["text"]


def test_practice_uses_the_closest_task_when_the_index_answers(client, local, monkeypatch):
    from backend.app.services import learning_plan, retrieval

    tasks = [
        published_task(11, "Fixture leading task."),
        published_task(12, "Fixture close task."),
        published_task(13, "Fixture supplemental task.", core=False),
    ]
    seen = []

    def rank(snapshot, root, code, topic, queries):
        seen.extend(queries)
        scores = [(tasks[2], 0.9), (tasks[1], 0.6), (tasks[0], 0.2)]
        rows = [SimpleNamespace(fact=t.fact, similarity=s) for t, s in scores]
        return [rows for _ in queries], "fixture"

    monkeypatch.setattr(learning_plan, "career_tasks", lambda *_: tasks)
    monkeypatch.setattr(retrieval, "rank_statements", rank)
    body = {"objective_ids": [SKILL], "profile": {"goals": ["private fixture goal"]}}
    practice = client.post(URL, json=body).json()["objectives"][0]["practice"]
    assert practice["basis"] == "closest_wording" and practice["task"] == "Fixture close task."
    # Only the public skill text is used as a query.
    assert seen == ["Fixture essential skill. Synthetic element definition."]


def test_start_week_and_goal_order(client, local, records, tmp_path):
    records[0]["transferable_skills"][0].update(scale_id="IM", value=4.5)
    test_careers.publish(tmp_path, records)
    items = matcher.RESOURCES.validate_json(matcher.REVIEWED.read_bytes())
    chosen = [r for r in items if r.id in ("engl101", "comm101")]
    for row, uid in zip(chosen, [SKILL, "2.B.1.a"], strict=True):
        row.skill_ids, row.reviewed_at, row.verified_at = [uid], NOW, NOW
    local.write_bytes(matcher.RESOURCES.dump_json(chosen))
    body = profile("does_not_have_skill") | {
        "objective_ids": ["2.B.1.a", SKILL],
        "preferences": {"weekly_hours": 10},
    }
    data = client.post(URL, json=body).json()
    # A reported absence leads, although the other skill is rated higher.
    assert [o["skill"]["element_id"] for o in data["objectives"]] == [SKILL, "2.B.1.a"]
    weeks = [(s["start_week"], s["end_week"]) for s in data["steps"]]
    first, second = (s["resource"]["hours"] for s in data["steps"])
    assert weeks[0] == (1, -(-first // 10))
    assert weeks[1] == (first // 10 + 1, -(-(first + second) // 10))


def test_link_check_identifies_itself(monkeypatch, rows):
    opener = MagicMock()
    monkeypatch.setattr(import_resources, "build_opener", lambda *_: opener)
    opener.open.side_effect = TimeoutError
    import_resources.verify(rows["engl101"])
    request = opener.open.call_args.args[0]
    assert request.get_header("User-agent") == "resource-link-check/1.0"
    assert request.full_url == rows["engl101"].url
