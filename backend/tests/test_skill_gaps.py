"""Synthetic observations exercise source links and self-report semantics only."""

import pytest

from backend.app.services.graph_service import graph_from_snapshot
from backend.tests import test_careers
from backend.tests.test_careers import publish

records = test_careers.records
client = test_careers.client
URL = "/careers/11-0000.00/skill-gaps"
ESSENTIAL = "Fixture essential skill"
TRANSFER = "Fixture transferable skill"


def report(name=ESSENTIAL, possession="does_not_have_skill"):
    return {"name": name, "possession": possession}


def analyze(client, *skills):
    response = client.post(URL, json={"profile": {"skills": list(skills)}})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["persisted"] is False
    return data


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"profile": {}},
        {"profile": {"subjects": [ESSENTIAL], "interests": [ESSENTIAL], "skills": []}},
    ],
)
def test_unreported_is_unknown(client, body):
    result = client.post(URL, json=body).json()
    assert result["status"] == "ready"
    assert result["learning_need_ids"] == []
    assert [(r["status"], r["basis"]) for r in result["comparisons"]] == [("unknown", "unreported")]


@pytest.mark.parametrize("answer", ["has_skill", "does_not_have_skill", "unknown"])
def test_exact_reports_citations_and_generation(client, answer):
    data = analyze(client, report("  FIXTURE   essential SKILL  ", answer))
    (row,) = data["comparisons"]
    assert row["status"] == answer and row["basis"] == "self_reported"
    assert data["learning_need_ids"] == (["2.A.1.a"] if answer == "does_not_have_skill" else [])
    snapshot = client.app.state.catalogue.snapshot()
    graph = graph_from_snapshot(snapshot)
    assert data["generation"] == snapshot.generation
    assert data["graph_generation"] == graph.metadata["graph_generation"]
    assert data["source"]["jurisdiction"] == "US" and data["attribution"] == snapshot.attribution
    evidence = row["evidence"]
    edge = next(e for e in graph.relationships if e["uid"] == evidence["edge_id"])
    assert edge["source_uid"].endswith("occupation:11-0000.00")
    assert edge["target_uid"].endswith(row["element_id"])
    assert evidence["relationship"] == edge["type"]
    for key in ("source_row", "source_file", "date", "scale_id"):
        assert evidence[key] == edge["properties"][key]
    assert evidence["importance"] == edge["properties"]["value"]
    for key in ("generation", "graph_generation"):
        assert client.post(URL, json={"generation": data[key]}).status_code == 200


def test_priority_is_importance_only(client, tmp_path, records):
    item = records[0]["transferable_skills"][0]
    item.update(scale_id="IM", scale_name="Importance", value=4.5)
    publish(tmp_path, records)
    skills = [report(), report(TRANSFER)]
    data = analyze(client, *skills)
    assert data["learning_need_ids"] == ["2.B.1.a", "2.A.1.a"]
    assert analyze(client, *reversed(skills)) == data
    assert analyze(client, report(), report(TRANSFER, "has_skill"))["learning_need_ids"] == [
        "2.A.1.a"
    ]
    item.update(value=3.0)
    publish(tmp_path, records)
    assert analyze(client, *skills)["learning_need_ids"] == ["2.A.1.a", "2.B.1.a"]
    item.update(value=2.99)
    publish(tmp_path, records)
    data = analyze(client, *skills)
    assert len(data["comparisons"]) == 2 and data["learning_need_ids"] == ["2.A.1.a"]


@pytest.mark.parametrize(
    "change", [{"recommend_suppress": True}, {"not_relevant": True}, {"scale_id": "LV"}]
)
def test_no_usable_importance(client, tmp_path, records, change):
    records[0]["essential_skills"][0].update(change)
    publish(tmp_path, records)
    data = analyze(client, report())
    assert data["status"] == "insufficient_evidence"
    assert data["outside_evidence"] == [ESSENTIAL]
    assert data["comparisons"] == data["learning_need_ids"] == []


def test_missing_families(client, records):
    url = f"/careers/{records[1]['occupation_id']}/skill-gaps"
    body = client.post(url, json={}).json()
    assert body["status"] == "insufficient_evidence" and not body["learning_need_ids"]


def test_ambiguous_label_even_when_only_one_rated(client, records, tmp_path):
    records[0]["transferable_skills"][0]["name"] = ESSENTIAL
    publish(tmp_path, records)
    data = analyze(client, report())
    assert data["unresolved"][0]["status"] == "ambiguous"
    assert data["comparisons"][0]["status"] == "unknown"
    assert not data["learning_need_ids"]


def test_unresolved_never_assigned(client):
    data = analyze(
        client, report("fixture essentail skill"), report("space propulsion"), report(TRANSFER)
    )
    assert [r["status"] for r in data["unresolved"]] == ["candidates", "unmapped"]
    assert data["outside_evidence"] == [TRANSFER]
    assert data["comparisons"][0]["status"] == "unknown"
    assert not data["learning_need_ids"]


def test_canonical_collisions_stay_unknown(client):
    data = analyze(client, report(), report("Ｆixture essential skill", "has_skill"))
    assert data["comparisons"][0]["basis"] == "conflicting_reports"
    assert data["comparisons"][0]["status"] == "unknown"
    assert not data["learning_need_ids"]


@pytest.mark.parametrize(
    "skills",
    [
        [report("")],
        [report(possession="confirmed")],
        [report() | {"source": "assessed"}],
        [report() | {"proficiency": "advanced"}],
        [report(), report(possession="has_skill")],
        [report()] * 51,
        ["private fixture text"],
        None,
    ],
)
def test_invalid_reports_are_private(client, skills):
    response = client.post(URL, json={"profile": {"skills": skills}})
    assert response.status_code == 422 and "private fixture text" not in response.text


def test_failed_requests(client, tmp_path):
    assert client.post(URL, json={"rank": 1}).status_code == 422
    assert client.post(URL, json={"generation": "stale"}).status_code == 409
    assert client.post("/careers/00-0000.00/skill-gaps", json={}).status_code == 404
    (tmp_path / "CURRENT.json").unlink()
    assert client.post(URL, json={}).status_code == 503


def test_priority_is_explained_and_unknown_is_never_a_gap(client):
    data = analyze(client)
    (skill,), (tool,) = data["comparisons"], data["technical"]
    assert skill["status"] == tool["status"] == "unknown" and data["learning_need_ids"] == []
    # Suggestions are open questions, listed even though nothing was reported.
    assert data["suggested_goal_ids"] == [skill["element_id"], tool["element_id"]]
    assert skill["priority"]["rank"] == tool["priority"]["rank"] == 1
    assert f"{skill['evidence']['importance']:g} out of 5" in skill["priority"]["basis"][0]
    assert skill["priority"]["shared_by"] == skill["priority"]["careers"] == 1
    assert tool["priority"]["in_demand"] is True and tool["priority"]["level"] == "high"
    assert "US job postings" in tool["priority"]["basis"][0]
    assert (
        skill["element_id"]
        not in analyze(client, report(possession="has_skill"))["suggested_goal_ids"]
    )


def test_reported_absence_leads_suggestions(client):
    tool = analyze(client)["technical"][0]
    data = analyze(client, report(tool["name"]))
    assert data["suggested_goal_ids"][0] == tool["element_id"]


def test_priority_order_from_public_counts():
    from backend.app.services.career_counts import CareerCounts, ranked, skill_priority
    from backend.app.services.career_counts import tool_priority as tool

    counts = CareerCounts(
        listed={("", "common"): 90, ("11", "common"): 9, ("", "own"): 9, ("11", "own"): 8},
        careers={("", "tool"): 100, ("11", "tool"): 10, ("", "skill"): 100, ("11", "skill"): 10},
        typical={"usual": 4.0, "special": 2.5},
    )
    rows = [
        (*tool(counts, "11-0000.00", "common", False, False), "A common tool", "common"),
        (*tool(counts, "11-0000.00", "own", False, False), "Own tool", "own"),
        (*tool(counts, "11-0000.00", "wanted", True, False), "Wanted tool", "wanted"),
    ]
    found = ranked(rows)
    assert sorted(found, key=lambda uid: found[uid].rank) == ["wanted", "own", "common"]
    assert [found[u].level for u in ("wanted", "own", "common")] == ["high", "medium", "low"]
    assert "80% of careers in the same job family" in found["own"].basis[0]
    order = {
        uid: skill_priority(counts, "11-0000.00", uid, value)
        for uid, value in [("usual", 4.0), ("special", 3.8), ("minor", 2.0)]
    }
    # A skill this career needs far more than most is distinctive, at a similar rating.
    assert order["special"][0] > order["usual"][0] > order["minor"][0]
    assert order["special"][1]["level"] == "high" and order["minor"][1]["level"] == "low"


def test_task_links_nest_and_core_tasks_lead(monkeypatch):
    from types import SimpleNamespace

    from backend.app.services import career_tasks as module

    def linked(key, task_id, kind="Core"):
        return dict(key=key, task_id=task_id, task_type=kind)

    rows = [
        linked("Task:1", "1", "Supplemental"),
        linked("Task:2", "2"),
        linked("DWA:4.A.1.a.1.I01.D01", "2"),
    ]
    monkeypatch.setattr(module, "graph", lambda: {"rows": {"11-0000.00": rows}})
    monkeypatch.setattr(module, "available", lambda row: True)
    facts = tuple(SimpleNamespace(element_id=f"Task:{i}", text=f"Fixture {i}") for i in (1, 2))
    pairs = [(SimpleNamespace(topic="tasks"), facts)]
    snapshot = SimpleNamespace(generation=module.GEN)
    first, second = module.career_tasks(snapshot, "11-0000.00", pairs)
    assert first.fact.element_id == "Task:2" and first.core and not second.core
    assert first.performs("4.A.1.a.1") and first.performs("4.A.1.a.1.I01.D01")
    assert not second.performs("4.A.1.a.1")
    assert module.career_tasks(SimpleNamespace(generation="other"), "11-0000.00", pairs) == []
