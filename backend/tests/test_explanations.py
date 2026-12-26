"""Synthetic catalogue only. Intercept SDK transport before any network I/O."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services import explanations, gemini, retrieval
from backend.app.services.evidence_corpus import ingest, passage_facts
from backend.tests import test_recommendations
from backend.tests.test_careers import publish
from backend.tests.test_evidence import FixtureEncoder

records = test_recommendations.records
catalogue = test_recommendations.catalogue
ranked_catalogue = test_recommendations.ranked_catalogue
URL = "/recommendations/explain"
LOCAL = URL + "/local"


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        llm_api_key="fixture-only",
        llm_model="fixture-model",
        catalogue_path=tmp_path / "catalogue",
        chroma_path=tmp_path / "chroma",
    )


@pytest.fixture
def client(settings, catalogue, ranked_catalogue):
    publish(settings.catalogue_path, catalogue)
    with TestClient(create_app(settings)) as client:
        yield client


def request_body(client, profile=None):
    profile = profile or {"interests": ["AGRICULTURE"], "goals": ["private fixture goal"]}
    data = client.post("/recommendations/skills", json=profile).json()
    return dict(
        profile=profile,
        occupation_id=data["suggestions"][0]["occupation"]["occupation_id"],
        strategy="skills_joint",
        generation=data["generation"],
        adult_consent=True,
    )


def test_gates(client, monkeypatch):
    monkeypatch.setattr(gemini, "generate", lambda *_: pytest.fail("unexpected generation"))
    body = request_body(client)
    for change, status in [
        ({"adult_consent": False}, 403),
        ({"adult_consent": 1}, 422),
        ({"adult_consent": "true"}, 422),
        ({"rank": 1}, 422),
        ({"generation": "old"}, 409),
        ({"occupation_id": "00-0000.00"}, 409),
        ({}, 503),
    ]:
        response = client.post(URL, json=body | change)
        assert response.status_code == status
        assert response.headers["cache-control"] == "no-store"
    for origin in ("null", "https://untrusted.example"):
        assert client.post(URL, json=body, headers={"Origin": origin}).status_code == 403
    del body["adult_consent"]
    assert client.post(URL, json=body).status_code == 422


def test_disabled(client, settings):
    settings.llm_model = ""
    assert client.post(URL, json=request_body(client)).json()["detail"]["code"] == "unavailable"


def index(client, tmp_path, monkeypatch):
    pytest.importorskip("chromadb")
    snapshot = client.app.state.catalogue.snapshot()
    ingest(snapshot, tmp_path / "corpus")
    retrieval.build_index(
        snapshot, tmp_path / "corpus", client.app.state.chroma_path, FixtureEncoder()
    )
    monkeypatch.setattr(retrieval, "local_encoder", FixtureEncoder)


def draft(**changes):
    """An answer the fixture career supports. Changes apply to the sentence about a skill."""
    skill = dict(
        topic="skills",
        text="You confirmed Writing, a skill that O*NET lists for this career.",
        evidence=["skills-1"],
    )
    work = dict(
        topic="work",
        text="The work involves some synthetic biology exposure.",
        evidence=["work-1"],
    )
    return {"sentences": [skill | changes, work]}


@pytest.mark.parametrize(
    ("possession", "expected"),
    [
        (None, "unknown"),
        ("unknown", "unknown"),
        ("has_skill", None),
        ("does_not_have_skill", "reported_absence"),
    ],
)
def test_sdk_to_cited_result(client, tmp_path, monkeypatch, possession, expected):
    pytest.importorskip("google.genai")
    index(client, tmp_path, monkeypatch)
    body = request_body(client)
    if possession:
        body["profile"]["skills"] = [dict(name="Writing", possession=possession)]
    calls = []

    def respond(self, request):
        payload = json.loads(request.content)
        calls.append(payload)
        part = {"text": json.dumps(draft())}
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {"finishReason": "STOP", "content": {"role": "model", "parts": [part]}}
                ]
            },
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    before = client.post("/recommendations/skills", json=body["profile"]).json()
    response = client.post(URL, json=body)
    assert response.status_code == 200, response.text
    assert len(calls) == 1 and calls[0]["generationConfig"]["responseJsonSchema"]
    for private in ("AGRICULTURE", "private fixture goal", "does_not_have_skill", "fixture-only"):
        assert private not in json.dumps(calls)
    # The student typed WRITING. Only the catalogue's own name leaves.
    assert "WRITING" not in json.dumps(calls)
    result = response.json()
    assert not result["persisted"] and "fixture-only" not in response.text
    assert result["mode"] == "gemini"
    # The provider's sentences stand apart. The local claims are the ones shown without it.
    assert [s["text"] for s in result["narrative"]] == [s["text"] for s in draft()["sentences"]]
    assert [s["sources"][0]["text"] for s in result["narrative"]] == [
        "Writing",
        "Synthetic biology exposure.",
    ]
    del body["adult_consent"]
    local = client.post(LOCAL, json=body).json()
    assert local["claims"] == result["claims"] and local["summary"] == result["summary"]
    assert local["narrative"] == [] and local["withheld"] is None
    (match,) = [c for c in result["claims"] if c["section"] == "skills"]
    assert match["kind"] == "reason" and match["inputs"] == ["WRITING"]
    checks = [
        c for c in result["claims"] if c["section"] == "next_checks" and c["quote"] == "Writing"
    ]
    if possession == "has_skill":
        assert not checks
    else:
        assert [c["kind"] for c in checks] == [expected]
        assert ("not a gap" in checks[0]["text"]) == (expected == "unknown")
    assert before == client.post("/recommendations/skills", json=body["profile"]).json()


def test_invalid_claims(client, tmp_path, monkeypatch):
    index(client, tmp_path, monkeypatch)
    body = request_body(client)
    for changes, diagnostic in [
        ({}, None),
        ({"evidence": ["wrong"]}, "evidence"),
        ({"evidence": ["skills-10"]}, "evidence"),
        ({"evidence": ["skills-1", "skills-1"]}, "evidence"),
        ({"evidence": ["work-1"]}, "evidence"),
        ({"topic": "interests"}, "evidence"),
        ({"text": "You confirmed Writing and unsupported Kubernetes for this career."}, "source"),
        ({"text": "Writing makes you ideal for this unsupported career."}, "claim"),
    ]:

        def generate(*_, changes=changes):
            return gemini.Draft.model_validate(draft(**changes))

        monkeypatch.setattr(gemini, "generate", generate)
        response = client.post(URL, json=body)
        assert response.status_code == (502 if changes else 200)
        assert "unsupported" not in response.text
        if changes:
            assert response.json()["detail"]["diagnostic"] == diagnostic


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (429, "limited"),
        (500, "unavailable"),
        (408, "timeout"),
        ("timeout", "timeout"),
        ("invalid", "invalid"),
        ("blocked", "invalid"),
    ],
)
def test_sdk_failures(settings, monkeypatch, failure, code):
    pytest.importorskip("google.genai")

    def fail(self, request):
        if failure == "timeout":
            raise httpx.ReadTimeout("sensitive")
        if isinstance(failure, int):
            return httpx.Response(
                failure, json={"error": {"code": failure, "message": "sensitive"}}
            )
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "SAFETY" if failure == "blocked" else "STOP",
                        "content": {"parts": [{"text": "sensitive"}]},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fail)
    with pytest.raises(gemini.GenerationError) as exc:
        gemini.generate(settings, {})
    assert str(exc.value) == code
    if isinstance(failure, int):
        assert exc.value.diagnostic == f"provider_{failure}"


def test_missing_support_never_sent(client, tmp_path, monkeypatch):

    index(client, tmp_path, monkeypatch)
    monkeypatch.setattr(explanations, "passage_facts", lambda *_: [])
    monkeypatch.setattr(gemini, "generate", lambda *_: pytest.fail("unexpected generation"))
    body = request_body(client)
    response = client.post(URL, json=body)
    assert response.status_code == 422 and response.json()["detail"]["code"] == "insufficient"
    response = client.post(LOCAL, json=local_body(client))
    assert response.status_code == 422 and response.json()["detail"]["code"] == "insufficient"


def local_body(client, profile=None):
    body = request_body(client, profile)
    del body["adult_consent"]
    return body


def test_local_explanation_needs_no_consent_provider_or_index(client, settings, monkeypatch):
    """The chroma folder is empty here and no provider is configured."""
    monkeypatch.setattr(gemini, "generate", lambda *_: pytest.fail("unexpected generation"))
    settings.llm_model = ""
    profile = {
        "interests": ["AGRICULTURE", "Fixture without a source"],
        "goals": ["private fixture goal"],
        "skills": [{"name": "Writing", "possession": "does_not_have_skill"}],
    }
    body = local_body(client, profile)
    response = client.post(LOCAL, json=body)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == client.post(LOCAL, json=body).json()
    data = response.json()
    assert data["mode"] == "local" and data["index_generation"] is None
    assert not data["persisted"] and "private fixture goal" not in response.text
    # The stubbed ranker matches one skill only, so the interests have no evidence to show.
    assert data["without_evidence"] == profile["interests"]
    pairs = passage_facts(client.app.state.catalogue.snapshot(), body["occupation_id"])
    canonical = {p.evidence_id: p.model_dump(mode="json") for p, _ in pairs}
    for claim in data["claims"]:
        source = canonical[claim["citation"]["evidence_id"]]
        assert all(claim["citation"][k] == v for k, v in source.items())
        assert claim["reference"] in source["references"]
        assert f"“{claim['quote']}”" in claim["text"] and claim["quote"] in source["excerpt"]
        assert claim["citation"]["retrieval"] == "source_join"
    for row in data["summary"]:
        assert row["supported_by"] and max(row["supported_by"]) < len(data["claims"])


def test_local_gates(client):
    body = local_body(client)
    for change, status in [
        ({"generation": "old"}, 409),
        ({"occupation_id": "00-0000.00"}, 409),
        ({"claims": ["unsupported"]}, 422),
    ]:
        assert client.post(LOCAL, json=body | change).status_code == status
    for origin in ("null", "https://untrusted.example"):
        assert client.post(LOCAL, json=body, headers={"Origin": origin}).status_code == 403


@pytest.mark.parametrize(
    "change,diagnostic",
    [
        (lambda c: setattr(c, "quote", "Guaranteed job"), "quote"),
        (lambda c: setattr(c, "text", "You will succeed in this career."), "quote"),
        (lambda c: setattr(c.reference, "source_row", 999999), "quote"),
        (lambda c: setattr(c.reference, "value", 7.0), "quote"),
        (lambda c: setattr(c.citation, "highlight", "Guaranteed job"), "quote"),
        (lambda c: setattr(c.citation, "excerpt", "Guaranteed job"), "citation"),
        (lambda c: setattr(c.citation, "evidence_id", "f" * 64), "citation"),
        (lambda c: setattr(c.citation, "occupation_id", "00-0000.00"), "citation"),
    ],
)
def test_forged_claims_are_discarded(client, change, diagnostic):
    from backend.app.schemas.explanations import Claim
    from backend.app.services.explanations import verify

    body = local_body(client)
    pairs = passage_facts(client.app.state.catalogue.snapshot(), body["occupation_id"])
    rows = client.post(LOCAL, json=body).json()["claims"]
    # Rebuild from JSON so that a change never reaches the cached source objects.
    claims = [Claim.model_validate_json(json.dumps(row)) for row in rows]
    assert verify(claims, pairs) == claims
    change(claims[-1])
    with pytest.raises(gemini.GenerationError) as exc:
        verify(claims, pairs)
    assert str(exc.value) == "invalid" and exc.value.diagnostic == diagnostic


def success():
    part = {"text": json.dumps(draft())}
    content = {"role": "model", "parts": [part]}
    return httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": content}]})


@pytest.mark.parametrize(
    "script,calls,outcome",
    [
        ([503, "ok"], 2, None),
        (["timeout", "ok"], 2, None),
        ([504, "ok"], 2, None),
        ([503, 503, "ok"], 2, "unavailable"),
        ([503, 429, "ok"], 2, "limited"),
        ([429, "ok"], 1, "limited"),
        ([500, "ok"], 1, "unavailable"),
        ([400, "ok"], 1, "unavailable"),
        (["json", "ok"], 1, "invalid"),
    ],
)
def test_one_retry_for_transient_failures_only(settings, monkeypatch, script, calls, outcome):
    pytest.importorskip("google.genai")
    waits = []
    sent = []
    monkeypatch.setattr(gemini.time, "sleep", waits.append)

    def respond(self, request):
        step = script[len(sent)]
        sent.append(request)
        if step == "timeout":
            raise httpx.ReadTimeout("sensitive")
        if step == "json":
            content = {"role": "model", "parts": [{"text": "sensitive"}]}
            row = {"finishReason": "STOP", "content": content}
            return httpx.Response(200, json={"candidates": [row]})
        if step == "ok":
            return success()
        return httpx.Response(step, json={"error": {"code": step, "message": "sensitive"}})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", respond)
    if outcome:
        with pytest.raises(gemini.GenerationError) as exc:
            gemini.generate(settings, {})
        assert str(exc.value) == outcome and "sensitive" not in repr(exc.value.__dict__)
    else:
        assert gemini.generate(settings, {}).model_dump() == draft()
    assert len(sent) == calls and waits == [gemini.RETRY_DELAY] * (calls - 1)


def test_no_retry_when_the_time_budget_is_spent(settings, monkeypatch):
    clock = iter([0, gemini.TOTAL_SECONDS - 5])
    monkeypatch.setattr(gemini.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(gemini.time, "sleep", lambda _: pytest.fail("unexpected retry"))

    def fail(*_):
        raise gemini.GenerationError("timeout")

    monkeypatch.setattr(gemini, "attempt", fail)
    with pytest.raises(gemini.GenerationError):
        gemini.generate(settings, {})


def task(uid, core, *activities):
    from types import SimpleNamespace

    from backend.app.services.career_tasks import CareerTask

    fact = SimpleNamespace(element_id=uid, text=f"Fixture task {uid}")
    return CareerTask(fact, None, core, frozenset(activities))


def test_task_choice_uses_exact_links_then_wording_then_core_order(monkeypatch):
    from types import SimpleNamespace

    from backend.app.services.explanations import Item, choose_tasks

    # Core tasks come first in the input, as career_tasks returns them.
    tasks = [task("1", True), task("2", True), task("3", True, "4.A.1.b.7"), task("4", False)]

    def score(item, similarity):
        return SimpleNamespace(fact=item.fact, similarity=similarity)

    reason = SimpleNamespace(node_kind="DWA", element_id="DWA:4.A.1.b.7")
    match = Item(SimpleNamespace(text="Fixture activity"), None, reason, inputs=("activity",))
    ranking = {"Writing": [score(tasks[3], 0.9), score(tasks[1], 0.5), score(tasks[0], 0.1)]}
    rows = choose_tasks(tasks, [match], ranking)
    assert [r.fact.element_id for r in rows] == ["3", "2", "1", "4"]
    assert rows[0].link == "Fixture activity" and rows[1].inputs == ("Writing",)
    # Task 4 is closer to Writing, so the sentence may only compare core tasks.
    monkeypatch.setattr(explanations, "cite", lambda item, text, section: text)
    assert "Among this career's core tasks" in explanations.task_claim(rows[1])
    # The unlinked and unmatched task says nothing about the student.
    assert not rows[2].link and not rows[2].inputs
    general = Item(match.fact, None, SimpleNamespace(node_kind="Activity", element_id="4.A.1.b"))
    assert choose_tasks(tasks, [general], {})[0].link == "Fixture activity"
    other = Item(match.fact, None, SimpleNamespace(node_kind="DWA", element_id="DWA:4.A.1"))
    assert tasks[2].performs("4.A.1") and not tasks[2].performs("4.A.1.b.70")
    assert choose_tasks(tasks[:2], [other], {})[0].link == ""


@pytest.mark.parametrize(
    "bad",
    [
        {"rank": 1},
        {"text": True},
        {"text": "x" * 401},
        {"evidence": "skills-1"},
        {"evidence": []},
        {"topic": "suitability"},
    ],
)
def test_draft_rejects_extra_claims_and_type_coercion(bad):
    from pydantic import ValidationError

    assert gemini.Draft.model_validate(draft())
    with pytest.raises(ValidationError):
        gemini.Draft.model_validate(draft(**bad))


@pytest.mark.parametrize(
    "finish,body,expected",
    [
        ("MAX_TOKENS", "private", "truncated"),
        ("SAFETY", "private", "finish"),
        ("STOP", "private", "json"),
        ("STOP", '{"sentences":[]}', "schema"),
    ],
)
def test_safe_diagnostics(finish, body, expected):
    from types import SimpleNamespace

    response = SimpleNamespace(candidates=[SimpleNamespace(finish_reason=finish)], text=body)
    with pytest.raises(gemini.GenerationError) as exc:
        gemini.parse_response(response)
    assert exc.value.diagnostic == expected
    assert str(exc.value) == "invalid"


def test_schema_binds_candidates_without_cross_request_state():
    evidence = {"skills": [{"id": "skills-1"}], "work": [{"id": "work-1"}, {"id": "work-2"}]}
    schema = gemini.response_schema({"evidence": evidence})
    fields = schema["$defs"]["Sentence"]["properties"]
    assert fields["evidence"]["items"]["enum"] == ["skills-1", "work-1", "work-2"]
    assert fields["topic"]["enum"] == ["skills", "work"]
    fields = gemini.response_schema({})["$defs"]["Sentence"]["properties"]
    assert "enum" not in fields["evidence"]["items"] and len(fields["topic"]["enum"]) == 5
