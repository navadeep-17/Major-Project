"""Follow one fictional student through the real API, offline, and check every join.

Résumé, confirmed skills, ranking, evidence, explanation, skill comparison and learning plan.
An invented skill and a provider outage must be rejected without changing the ranking.
"""

import json
import logging
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

LINES = [
    "B.Tech Computer Science",
    "Skills: Programming",
    "Projects",
    "Built a library API with Python, Django and PostgreSQL.",
    "Experience",
    "Packaged the library with Docker.",
    "No experience with Excel.",
    "Certifications",
    "Git fundamentals workshop",
]
FOUND = {"Programming", "Python", "Django", "PostgreSQL", "Docker", "Git"}
ACTIVITY = "Design software applications."


def provider(failure):
    """Stand in for the network. Nothing leaves this process."""
    import httpx

    def reply(_, request):
        if failure == "provider_503":
            return httpx.Response(503, json={"error": {"code": 503, "message": "discard-me"}})
        sent = json.loads(json.loads(request.content)["contents"][0]["parts"][0]["text"])
        skill = sent["evidence"]["skills"][0]
        text = f"You confirmed {skill['text']} and Discard-Me, listed for this career."
        row = dict(topic="skills", text=text, evidence=[skill["id"]])
        content = {"role": "model", "parts": [{"text": json.dumps({"sentences": [row]})}]}
        return httpx.Response(
            200, json={"candidates": [{"finishReason": "STOP", "content": content}]}
        )

    return patch.object(httpx.HTTPTransport, "handle_request", reply)


def run(client):
    from backend.tests.test_resumes import PDF, docx, pdf, send
    from evaluation.cases import profile

    def post(path, body):
        return client.post(path, json=body).raise_for_status().json()

    review = send(client, docx(LINES)).raise_for_status().json()
    assert review == send(client, pdf(LINES), PDF).raise_for_status().json()
    skills = [
        dict(
            name=m["candidates"][0]["name"],
            possession="has_skill",
            source="resume_self_reported",
            canonical_element_id=m["canonical_element_id"],
        )
        for entry in review["skills"]
        if (m := entry["mapping"])["status"] == "exact"
    ]
    # The line that denies Excel must not become a skill.
    assert {s["name"] for s in skills} == FOUND
    print("Résumé: DOCX and PDF agree,", len(skills), "skills, denied skill left out")

    student = dict(
        skills=skills,
        contexts=profile("Python", ACTIVITY).model_dump(mode="json")["contexts"],
    )
    ranked = post("/recommendations/skills", student)
    assert ranked == post("/recommendations/skills", student)
    assert len(ranked["suggestions"]) == 8 and ranked["method"] == "cc-sk10-joint"
    traces = post("/recommendations/skills/inspect", student)
    for item, trace in zip(ranked["suggestions"], traces, strict=True):
        parts = trace["gcn"] + trace["gmf"] + sum(trace["evidence"].values())
        assert abs(parts - item["score"]) < 1e-4
        assert trace["occupation_id"] == item["occupation"]["occupation_id"]
    top = ranked["suggestions"][0]["occupation"]
    code = top["occupation_id"]
    print("Ranking:", " | ".join(s["occupation"]["title"] for s in ranked["suggestions"][:5]))

    base = dict(generation=ranked["generation"], profile=student)
    ask = dict(base, occupation_id=code, strategy="skills_joint")
    local = post("/recommendations/explain/local", ask)
    assert local["mode"] == "local" and local["claims"]
    assert all(c["citation"]["occupation_id"] == code for c in local["claims"])
    assert all(c["quote"] in c["text"] for c in local["claims"])
    print("Explanation:", len(local["claims"]), "claims, each quoting its source row")

    consent = dict(ask, adult_consent=True)
    refused = client.post("/recommendations/explain", json=dict(ask, adult_consent=False))
    assert refused.status_code == 403
    for failure, status in (("source", 502), ("provider_503", 503)):
        with provider(failure):
            answer = client.post("/recommendations/explain", json=consent)
        assert answer.status_code == status and "discard-me" not in answer.text.casefold()
        assert answer.json()["detail"]["diagnostic"] == failure
        assert ranked == post("/recommendations/skills", student)
    print("Provider: no consent, invented skill and outage all refused, ranking unchanged")

    gaps = post(f"/careers/{code}/skill-gaps", base)
    assert not gaps["learning_need_ids"]
    assert any(t["status"] == "has_skill" for t in gaps["technical"])
    goals = gaps["suggested_goal_ids"][:2]
    plan = post(f"/careers/{code}/roadmap", dict(base, objective_ids=goals))
    assert {o["basis"] for o in plan["objectives"]} == {"student_choice"}
    print("Plan:", plan["status"], "for", ", ".join(o["skill"]["name"] for o in plan["objectives"]))


def main():
    logging.disable(logging.CRITICAL)
    with TemporaryDirectory() as folder:
        store = str(Path(folder) / "accounts.sqlite3")
        with patch.dict(os.environ, PROFILE_DB_PATH=store, HF_HUB_OFFLINE="1"):
            from fastapi.testclient import TestClient

            from backend.app.core.config import Settings
            from backend.app.main import create_app

            settings = Settings(_env_file=None, llm_model="offline", llm_api_key="offline")
            with TestClient(create_app(settings)) as client:
                run(client)


if __name__ == "__main__":
    main()
