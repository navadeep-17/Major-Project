"""Restoring the model on computers that cannot repeat the fit, including Windows."""

import gzip
import json
import socket
import zipfile
from hashlib import sha256
from types import SimpleNamespace

import pytest

from backend.app.services import context_graph, resume_parser
from scripts import restore_model, start


def sha(data):
    return sha256(data).hexdigest()


@pytest.fixture
def pack(tmp_path, monkeypatch):
    """A tiny pack with its own lock. No real model or catalogue is involved."""
    content = b'{"nodes":{},"rows":{},"version":"test"}'
    catalogue, model, mapping = b"{}\n", b"weights", b"[]"
    manifest = json.dumps({"outputs": {"catalogue.jsonl": {"sha256": sha(catalogue)}}}).encode()
    generation = sha(manifest)
    folder = f"data/processed/onet-31.0/{generation}"
    files = {
        "private/cc-sk10/model.safetensors": model,
        "private/cc-sk10/mapping.json": mapping,
        "private/cc-sk4/context.json.gz": gzip.compress(content, mtime=0),
        f"{folder}/manifest.json": manifest,
        f"{folder}/catalogue.jsonl": catalogue,
    }
    root = tmp_path / "repository"
    root.mkdir()
    monkeypatch.setattr(restore_model, "ROOT", root)
    monkeypatch.setattr(
        restore_model, "locked", lambda: {"checkpoint": sha(model), "mapping": sha(mapping)}
    )
    monkeypatch.setattr(context_graph, "GEN", generation)
    monkeypatch.setattr(context_graph, "CONTENT", sha(content))

    def write(**changes):
        path = tmp_path / "pack.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in (files | changes.get("files", {})).items():
                archive.writestr(restore_model.PREFIX + name, data)
            for name, data in changes.get("extra", {}).items():
                archive.writestr(name, data)
        return path

    return SimpleNamespace(root=root, files=files, write=write, content=content)


@pytest.mark.parametrize("system", [3, 10, 11, 19, 255])
def test_graph_check_ignores_the_operating_system_in_the_gzip_header(monkeypatch, system):
    content = b'{"version":"test"}'
    monkeypatch.setattr(context_graph, "CONTENT", sha(content))
    raw = bytearray(gzip.compress(content, mtime=0))
    raw[9] = system
    assert context_graph.unpack(bytes(raw)) == content


def test_graph_check_rejects_changed_and_truncated_content(monkeypatch):
    content = b'{"version":"test"}' * 50
    monkeypatch.setattr(context_graph, "CONTENT", sha(content))
    raw = gzip.compress(content)
    for bad in (b"", b"broken", raw[:-12], gzip.compress(content + b" ")):
        with pytest.raises(ValueError, match="Corrupt"):
            context_graph.unpack(bad)


def test_pack_is_placed_and_can_be_repeated(pack):
    path = pack.write()
    for _ in range(2):
        restore_model.unpack(path)
        for name, data in pack.files.items():
            assert (pack.root / restore_model.PLACES.get(name, name)).read_bytes() == data
    pointer = json.loads((pack.root / "data/processed/onet-31.0/CURRENT.json").read_bytes())
    assert pointer["generation"] == context_graph.GEN
    assert not list(pack.root.rglob("*.partial"))


@pytest.mark.parametrize(
    "name", ["private/cc-sk10/model.safetensors", "private/cc-sk4/context.json.gz"]
)
def test_pack_with_a_changed_file_places_nothing(pack, name):
    with pytest.raises(SystemExit, match="does not match"):
        restore_model.unpack(pack.write(files={name: b"changed"}))
    assert not list(pack.root.iterdir())


def test_pack_never_writes_unknown_or_escaping_paths(pack):
    restore_model.unpack(pack.write(extra={"../outside.txt": b"x", "Career-Compass/.env": b"x"}))
    assert not (pack.root.parent / "outside.txt").exists()
    assert not (pack.root / ".env").exists()


def test_pack_never_replaces_a_different_model(pack):
    model = pack.root / "storage/model/model.safetensors"
    model.parent.mkdir(parents=True)
    model.write_bytes(b"mine")
    with pytest.raises(SystemExit, match="Move it aside"):
        restore_model.unpack(pack.write())
    assert model.read_bytes() == b"mine"


def test_a_model_trained_here_is_served_and_labelled(tmp_path, monkeypatch):
    from backend.app.services.ranking import inference

    lock = tmp_path / "lock.json"
    lock.write_text(json.dumps({"checkpoint": "theirs", "mapping": "m"}), encoding="utf-8")
    monkeypatch.setattr(inference, "LOCK", lock)
    monkeypatch.setattr(inference, "ROOT", tmp_path)
    assert inference.expected()["checkpoint"] == "theirs"
    assert inference.published("theirs")
    (tmp_path / "local.json").write_text('{"checkpoint": "ours"}', encoding="utf-8")
    assert inference.expected() == {"checkpoint": "ours", "mapping": "m"}
    assert not inference.published("ours")


def test_a_local_model_is_never_mistaken_for_the_published_one(tmp_path, monkeypatch):
    (tmp_path / "local.json").write_text('{"checkpoint": "ours"}', encoding="utf-8")
    monkeypatch.setattr(restore_model, "MODEL", tmp_path)
    assert restore_model.expected_model() == "ours"
    with pytest.raises(SystemExit, match="trained here"):
        restore_model.current()


def test_missing_or_damaged_pack_is_explained(tmp_path):
    damaged = tmp_path / "damaged.zip"
    damaged.write_bytes(b"not a zip")
    for path in (tmp_path / "absent.zip", damaged):
        with pytest.raises(SystemExit, match="Cannot open"):
            restore_model.unpack(path)


def test_memory_limit_counts_the_real_worker_behind_a_windows_launcher(monkeypatch):
    def process(size, *children):
        return SimpleNamespace(
            memory_info=lambda: SimpleNamespace(rss=size), children=lambda recursive: children
        )

    pytest.importorskip("psutil")
    launcher = process(4, process(300))
    monkeypatch.setattr(resume_parser.sys, "platform", "win32")
    assert resume_parser.memory(launcher) == 304
    monkeypatch.setattr(resume_parser.sys, "platform", "linux")
    assert resume_parser.memory(launcher) == 4


def test_launcher_refuses_a_port_in_use():
    with socket.socket() as busy:
        busy.bind((start.HOST, 0))
        busy.listen()
        with pytest.raises(SystemExit, match="Stop the existing listener"):
            start.check_ports([busy.getsockname()[1]])


def test_a_stopped_write_never_leaves_half_a_file(tmp_path, monkeypatch):
    target = tmp_path / "raw/archive.zip"

    def stopped(*_):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(restore_model.os, "replace", stopped)
        with pytest.raises(KeyboardInterrupt):
            restore_model.place(target, b"content")
    assert not target.exists()
    restore_model.place(target, b"content")
    assert target.read_bytes() == b"content" and len(list(target.parent.iterdir())) == 1


def test_a_damaged_download_says_how_to_recover(tmp_path, monkeypatch):
    monkeypatch.setattr(restore_model, "ARCHIVE", tmp_path / "archive.zip")
    restore_model.ARCHIVE.write_bytes(b"half")
    with pytest.raises(SystemExit, match="Delete it and run again"):
        restore_model.download()
