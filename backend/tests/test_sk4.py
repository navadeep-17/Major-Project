"""Offline checks on context semantics, verification, and aggregate promotion evidence."""

import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.app.schemas.profiles import StudentProfile
from backend.app.services import context_graph as cg
from backend.app.services import gemini
from backend.app.services.explanations import validate_claims


def test_explicit_context_only():
    p = StudentProfile(
        education={"field_of_study": "Civil Engineering"}, subjects=["Physics"], goals=["design"]
    )
    assert not p.contexts and not p.skills
    for status in (False, 1, "true", None):
        with pytest.raises(ValidationError):
            StudentProfile(
                contexts=[dict(key="Knowledge:x", name="Physics", role="field", confirmed=status)]
            )


def test_weights_no_double_count_or_filter(monkeypatch):
    pytest.importorskip("torch")
    from ml.sk4 import context as cr

    monkeypatch.setattr(cr, "strengths", lambda: {"k": {"a": (0.5, {})}, "d": {"b": (1.0, {})}})
    ids = ["a", "b", "c"]
    assert cr.adjustment([], ids).tolist() == [0, 0, 0]
    x = cr.adjustment([("field", "k"), ("field", "k"), ("career", "d")], ids)
    assert x.tolist() == pytest.approx([0.1, 0.8, 0])
    with pytest.raises(ValueError):
        cr.adjustment([("interest", "unreviewed")], ids)


def test_unique_skips_suppressed_and_repeated_paths():
    data = {
        "rows": {
            "job": [
                dict(key="a", recommend_suppress="Y"),
                dict(key="b", not_relevant="Y"),
                dict(key="c", source_row=4),
                dict(key="c", source_row=5),
            ]
        },
        "nodes": {"c": {"name": "example"}},
    }
    assert [r["source_row"] for r, _ in cg.unique(data, "job")] == [4]


def test_context_pack_integrity(tmp_path, monkeypatch):
    f = tmp_path / "context.json.gz"
    f.write_bytes(b"broken")
    monkeypatch.setattr(cg, "FILE", f)
    with pytest.raises(ValueError, match="Corrupt"):
        cg.graph()


@pytest.mark.parametrize(
    "focus,citation,quote",
    [
        ("preparation", "ok", "task"),
        ("interest", "other", "task"),
        ("interest", "ok", "unverified"),
    ],
)
def test_context_evidence_rejects_unsupported_selection(focus, citation, quote):
    choice = gemini.Selection(reason_id=0, citation=citation, quote=quote, focus=focus)
    matches = [
        (
            SimpleNamespace(input_field="activity"),
            SimpleNamespace(text="task"),
            SimpleNamespace(evidence_id="ok"),
        )
    ]
    with pytest.raises(gemini.GenerationError):
        validate_claims(gemini.Draft(claims=[choice]), matches, contextual=True)


def test_public_decision_and_integrity():
    from hashlib import sha256

    lock = json.loads((cg.DOC / "lock.json").read_bytes())
    assert sha256((cg.DOC / "protocol.md").read_bytes()).hexdigest() == lock["protocol"]
    assert sha256((cg.DOC / "graph.json").read_bytes()).hexdigest() == lock["graph"]
    z = json.loads((cg.DOC / "results.json").read_bytes())
    assert all(z["checks"].values()) and lock["final"] >= 150
    assert z["full"]["SK3"]["delta"]["interval"][5][0] > 0
    assert z["masked"]["mean"][2] >= -0.03
    assert sum(r["passed"] for r in z["pairs"]) >= 3


def test_context_search_needs_a_letter_and_starts_at_a_word(monkeypatch):
    from backend.app.services import context_rank, embeddings

    def missing():
        raise embeddings.EmbeddingsUnavailable

    names = {"a": "Fine Arts", "b": "Start vehicles or material-moving equipment."}
    nodes = {k: {"kind": "DWA", "name": name} for k, name in names.items()}
    monkeypatch.setattr(context_rank, "graph", lambda: {"nodes": nodes})
    monkeypatch.setattr(context_rank, "strengths", lambda: nodes)
    monkeypatch.setattr(embeddings, "local_encoder", missing)
    assert [r["key"] for r in context_rank.search("art")] == ["a"]
    assert context_rank.search("-") == context_rank.search(" , ") == []
