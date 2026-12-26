"""Guard tests only. Never open a real service."""

import sys

import pytest

from scripts import neo4j_lab


def test_lab_rejects_existing_database_and_remote_target(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    config = tmp_path / "lab.env"
    monkeypatch.setattr(neo4j_lab, "HOME", home)
    monkeypatch.setattr(neo4j_lab, "CONFIG", config)
    monkeypatch.setattr(neo4j_lab, "ROOT", tmp_path)
    monkeypatch.setattr(neo4j_lab.os, "umask", lambda _: None)
    monkeypatch.setattr(
        neo4j_lab.subprocess, "run", lambda *a, **k: pytest.fail("unexpected command")
    )
    with pytest.raises(ValueError):
        neo4j_lab.initialize()
    config.write_text(
        "NEO4J_URI=bolt://outside.invalid\nNEO4J_USERNAME=neo4j\nNEO4J_PASSWORD=" + "x" * 64,
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "argv", ["lab", "import"])
    with pytest.raises(SystemExit) as caught:
        neo4j_lab.main()
    assert caught.value.code == 2
