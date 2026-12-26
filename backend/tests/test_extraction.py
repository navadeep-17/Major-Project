"""Reviewed designed cases only. No student data or study approvals."""

import json

import pytest
from fastapi import HTTPException

from backend.tests import test_careers, test_resumes
from evaluation.extraction import aggregate, counts, evaluate, table
from evaluation.metrics import sha256

client = test_careers.client
records = test_careers.records


def test_arithmetic():
    rows = [counts(set("abc"), set("ad")), counts(set(), set())]
    result = aggregate(rows)
    assert result["micro"] == {"precision": 1 / 3, "recall": 1 / 2, "f1": 2 / 5}
    assert result["macro"]["precision"]["n"] == 1
    assert result["no_predictions"] == 1
    assert aggregate([(0, 0, 0)])["micro"]["f1"] is None
    assert aggregate([(0, 0, 1)])["micro"]["f1"] == 0


@pytest.fixture
def corpus(client, tmp_path):
    repo = client.app.state.catalogue
    snapshot = repo.snapshot()
    skill = next(
        c.element_id for c in snapshot.skill_concepts if c.name == "Fixture essential skill"
    )
    refs = []
    for filename, data, skills in [
        ("alpha.pdf", test_resumes.pdf(), [skill]),
        ("beta.docx", test_resumes.docx(["Education", "Design studies"]), []),
    ]:
        (tmp_path / filename).write_bytes(data)
        refs.append(
            dict(
                document=filename,
                sha256=sha256(data),
                skills=skills,
                permitted=True,
                independently_reviewed=True,
            )
        )
    manifest = dict(
        purpose="designed_cases",
        catalogue_generation=snapshot.generation,
        approval_ref=None,
        references=refs,
    )

    def run():
        (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        return evaluate(tmp_path, repo)

    return manifest, run


def test_designed_only(corpus):
    _, run = corpus
    result = run()
    assert result["methods"]["exact"]["tp"] == 1
    assert result["methods"]["all_options"]["no_predictions"] == 1
    assert "designed_cases" in table(result)
    for term in ("alpha.pdf", "Design studies", "Fixture essential skill"):
        assert term not in json.dumps(result)


@pytest.mark.parametrize(
    "change",
    [
        {"permitted": False},
        {"permitted": "yes"},
        {"independently_reviewed": False},
        {"document": "../alpha.pdf"},
        {"skills": ["unknown"]},
        {"sha256": "a" * 64},
    ],
)
def test_invalid_reference(corpus, change):
    manifest, run = corpus
    manifest["references"][0].update(change)
    with pytest.raises(ValueError):
        run()


def test_missing_approval_duplicate_generation(corpus):
    manifest, run = corpus
    for change in [
        {"purpose": "approved_study"},
        {"catalogue_generation": "stale"},
        {"references": manifest["references"] * 2},
    ]:
        before = manifest.copy()
        manifest.update(change)
        with pytest.raises(ValueError):
            run()
        manifest.update(before)


def test_failure_is_not_silently_skipped(corpus, tmp_path):
    manifest, run = corpus
    data = test_resumes.pdf(scan=True)
    (tmp_path / "alpha.pdf").write_bytes(data)
    manifest["references"][0]["sha256"] = sha256(data)
    with pytest.raises(HTTPException):
        run()


def test_approximation_is_only_an_option(corpus, tmp_path):
    manifest, run = corpus
    data = test_resumes.docx(["Skills: Fixture essential skil"])
    (tmp_path / "beta.docx").write_bytes(data)
    first, second = manifest["references"]
    second.update(sha256=sha256(data), skills=first["skills"])
    methods = run()["methods"]
    assert methods["exact"]["fn"] == 1
    assert methods["all_options"]["fn"] == 0


def test_private_cli_failure_does_not_echo_input(tmp_path, monkeypatch, capsys):
    from evaluation.extraction import main

    (tmp_path / "manifest.json").write_text('{"unexpected":"private-marker"}', encoding="utf-8")
    monkeypatch.setattr(
        "sys.argv",
        ["extraction", "--folder", str(tmp_path), "--output", "evaluation/results/unused"],
    )
    with pytest.raises(SystemExit) as error:
        main()
    assert error.value.code == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert "private-marker" not in captured.err and str(tmp_path) not in captured.err
