"""Fictional documents and isolated source fixtures only."""

from types import SimpleNamespace

import pytest

from backend.app.repositories.catalogue import SkillConcept
from backend.app.services import concept_review as concepts
from backend.app.services.resume_parser import parse, proposals
from backend.tests import test_careers
from backend.tests.test_resumes import docx, pdf

client = test_careers.client
records = test_careers.records
BASE = "/careers/11-0000.00"


@pytest.mark.parametrize("kind,build", [("pdf", pdf), ("docx", docx)])
def test_technical_sections(kind, build):
    names = [
        "Python",
        "PostgreSQL",
        "Django",
        "Git",
        "Docker",
        "Microsoft Excel",
        "Oracle Java",
        "Sun Microsystems Java",
        "C++",
        "React",
    ]
    lookup = {n.lower(): [SkillConcept(str(i), n, "fixture")] for i, n in enumerate(names)}
    lines = [
        "Projects",
        "Built with Django and PostgreSQL.",
        "Didn't use Excel",
        "No Java",
        "Experience",
        "Packaged Python with Docker",
        "We react to changes",
        "Certifications",
        "Git and C++",
        "Java",
        "References",
        "React",
    ]
    result = proposals(parse(build(lines), kind), [], lookup)
    assert [(r["line"], r["mapping"].input) for r in result["skills"]] == [
        (2, "Django"),
        (2, "PostgreSQL"),
        (6, "Python"),
        (6, "Docker"),
        (9, "Git"),
        (9, "C++"),
        (10, "Java"),
    ]
    assert result["skills"][-1]["mapping"].status == "ambiguous"
    assert result["skills"][-1]["mapping"].canonical_element_id is None
    assert "experience" not in result


def test_tool_claims_and_roadmap(client):
    def check(*skills):
        response = client.post(BASE + "/skill-gaps", json={"profile": {"skills": skills}})
        assert response.status_code == 200
        data = response.json()
        assert not data["learning_need_ids"]
        return data["technical"][0]

    tool = check()
    assert tool["basis"] == "unreported" and tool["status"] == "unknown"
    assert "importance" not in tool["evidence"]
    assert tool["evidence"]["source_file"] == "Software Skills.txt"
    uid = tool["element_id"]
    positive = dict(
        name=tool["name"],
        possession="has_skill",
        source="resume_self_reported",
        canonical_element_id=uid,
    )
    negative = dict(name="Ｆ" + tool["name"][1:], possession="does_not_have_skill")
    assert check(positive)["sources"] == ["resume_self_reported"]
    assert check(negative)["status"] == "does_not_have_skill"
    assert check(positive, negative)["basis"] == "conflicting_reports"
    assert check(positive, negative)["status"] == "unknown"
    assert check(dict(positive, canonical_element_id="stale"))["status"] == "unknown"
    assert not client.post(BASE + "/roadmap", json={"profile": {"skills": [negative]}}).json()[
        "objectives"
    ]
    plan = client.post(BASE + "/roadmap", json={"objective_ids": [uid]}).json()
    assert plan["objectives"][0]["basis"] == "student_choice"
    assert not plan["steps"]
    assert client.post(BASE + "/roadmap", json={"objective_ids": ["sw:invalid"]}).status_code == 422


@pytest.fixture
def lookup(monkeypatch):
    np = pytest.importorskip("numpy")
    torch = pytest.importorskip("torch")
    from backend.app.schemas.careers import OccupationSource

    nodes = [
        dict(kind="Skill", name="Writing", element_id="id"),
        dict(kind="Activity", name="Unrelated"),
        dict(kind="Software", name="Rare Python tool", element_id="e", uid="Software:rare"),
        dict(kind="Software", name="Python", element_id="e", uid="Software:python"),
    ]
    snapshot = SimpleNamespace(
        generation="fixture",
        source=OccupationSource.model_construct(),
        attribution="fixture",
        software_concepts={},
    )
    model = SimpleNamespace(observed=torch.tensor([[1, 1], [1, 1], [0, 1], [1, 1]]))
    monkeypatch.setattr(concepts, "bundle", lambda *_: (model, dict(nodes=nodes), "fixture"))
    monkeypatch.setattr(concepts, "vectors", lambda *_: np.eye(3))
    monkeypatch.setattr(concepts, "local_encoder", lambda: None)
    concepts._names.clear()

    def review(text):
        return concepts.review(text, snapshot).mappings[0]

    review.snapshot = snapshot
    yield review
    concepts._names.clear()


def points(monkeypatch, *scores):
    np = pytest.importorskip("numpy")
    monkeypatch.setattr(concepts, "encode", lambda *_: np.array([scores]))


def found(mapping):
    return [(row.name, row.match) for row in mapping.candidates]


def test_semantic_review_only(lookup, monkeypatch):
    points(monkeypatch, 1.0, 0.0, 0.0)
    match = lookup("written communication")
    assert match.status == "candidates" and match.canonical_element_id is None
    assert found(match) == [("Writing", "semantic")]
    assert not lookup("without writing").candidates


def test_partial_names_complete_by_how_widely_they_are_listed(lookup, monkeypatch):
    points(monkeypatch, 0.0, 0.0, 0.0)
    match = lookup("Pyth")
    assert match.status == "candidates"
    assert found(match) == [("Python", "completion"), ("Rare Python tool", "completion")]
    assert found(lookup("Python")) == [("Python", "exact_name")]


def test_product_names_need_a_closer_meaning_than_skills(lookup, monkeypatch):
    points(monkeypatch, 0.56, 0.61, 0.61)
    assert found(lookup("zzqx nonsense")) == [("Writing", "semantic")]


def test_completions_survive_a_missing_encoder(lookup, monkeypatch):
    def missing(*_):
        raise concepts.EmbeddingsUnavailable

    monkeypatch.setattr(concepts, "encode", missing)
    assert found(lookup("Writ")) == [("Writing", "completion")]
    with pytest.raises(concepts.EmbeddingsUnavailable):
        lookup("zzqx")


def test_withheld_education_is_never_called_the_most_common():
    from backend.app.services.ranking.present import most_common

    assert most_common([("Degree", 84.8), ("Diploma", 10.0)]) == ("Degree", 84.8)
    assert most_common([("Diploma", 19.77), ("None", 0.0)]) is None
    assert most_common([]) is None


def twice(name="Microsoft Outlook"):
    """One product under two categories, as O*NET files most tools the ranker lacks."""
    return [SkillConcept(f"sw:{c}:x", name, c) for c in ("mail", "calendar")]


def test_product_under_two_categories_is_found_and_marked(lookup, monkeypatch):
    points(monkeypatch, 0.0, 0.0, 0.0)
    lookup.snapshot.software_concepts["microsoft outlook"] = twice()
    monkeypatch.setattr(
        concepts, "career_counts", lambda _: SimpleNamespace(listed={("", "sw:mail:x"): 642})
    )
    for text, method in (("Microsoft Outlook", "exact_name"), ("outl", "completion")):
        match = lookup(text)
        assert found(match) == [("Microsoft Outlook", method)] and match.status == "candidates"
        assert not match.candidates[0].used_in_ranking
    assert lookup("Python").candidates[0].used_in_ranking


@pytest.mark.parametrize("chosen", [None, 0, 1])
def test_one_answer_covers_every_listing_of_a_product(client, records, tmp_path, chosen):
    tool = records[0]["software_skills"][0]
    other = dict(tool, element_id=tool["element_id"] + ".9", source_row=tool["source_row"] + 1)
    records[1]["software_skills"] = [other]
    test_careers.publish(tmp_path, records)
    ids = [
        c.element_id
        for c in client.app.state.catalogue.snapshot().software_concepts[
            tool["workplace_example"].casefold()
        ]
    ]
    assert len(ids) == 2
    skill = dict(
        name=tool["workplace_example"],
        possession="has_skill",
        canonical_element_id=None if chosen is None else ids[chosen],
    )
    data = client.post(BASE + "/skill-gaps", json={"profile": {"skills": [skill]}}).json()
    assert [r["status"] for r in data["technical"]] == ["has_skill"]
    assert not data["outside_evidence"] and not data["unresolved"]
