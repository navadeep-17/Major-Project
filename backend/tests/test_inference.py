"""What the ranker accepts from a student, and which files it refuses."""

import pytest

from backend.app.services.ranking import inference


def test_ambiguous_software_and_confirmed_only():
    from backend.app.repositories.catalogue import SkillConcept
    from backend.app.schemas.profiles import StudentProfile
    from backend.app.services.ranking.inference import features
    from backend.app.services.resume_parser import proposals
    from backend.app.services.software import identifier

    labels = [
        "Python",
        "Oracle Java",
        "Sun Microsystems Java",
        "Git",
        "Structured query language SQL",
    ]
    tools = {n.casefold(): [SkillConcept(str(i), n, None)] for i, n in enumerate(labels)}
    rows = proposals("Skills: Python, Java, SQL\nNo experience with Git", [], tools)["skills"]
    assert [r["mapping"].status for r in rows] == ["exact", "ambiguous", "exact"]
    assert not rows[1]["mapping"].canonical_element_id
    nodes = [
        dict(kind="Software", name=n, uid=f"software:id:{i}", element_id="id")
        for i, n in enumerate(labels)
    ]

    def match(*skills):
        return features(StudentProfile(skills=list(skills)), nodes)[0]

    positive = dict(name="Python", possession="has_skill")
    confirmed = dict(
        **positive, source="resume_self_reported", canonical_element_id=identifier(nodes[0])
    )
    assert match(confirmed) == match(positive) == {0: ("skills", "Python")}
    assert not match(dict(name="Python"))
    assert not match(dict(confirmed, canonical_element_id=None))
    assert not match(dict(confirmed, canonical_element_id=identifier(nodes[1])))
    assert not match(positive, dict(name="Ｐython", possession="does_not_have_skill"))
    assert not match(dict(positive, name="Java"))
    assert not match(dict(positive, name="SQL"), dict(name=labels[-1], possession="unknown"))


def test_integrity_and_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(inference, "ROOT", tmp_path)
    with pytest.raises(inference.ModelUnavailable):
        inference.bundle("fixture")
    p = tmp_path / "test"
    p.write_bytes(b"invalid")
    with pytest.raises(inference.ModelUnavailable):
        inference.checked(p, "0" * 64)


def test_every_role_of_one_concept_scores_the_same():
    """The picker's roles only change wording. The model has no input for them."""
    torch = pytest.importorskip("torch")
    seen = []

    def model(skills, context, trace):
        seen.append((skills.tolist(), context.tolist()))
        return torch.zeros(1, 2)

    for role in ("knowledge", "career", "learning"):
        inference.score(model, {3: ("skills", "Python")}, {(role, 7): "Biology"})
    inference.score(
        model, {3: ("skills", "Python")}, {("knowledge", 7): "Biology", ("learning", 7): "Biology"}
    )
    assert seen == [([[3]], [[7]])] * 4
