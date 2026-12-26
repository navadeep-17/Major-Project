"""Restore the deployed ranker and verify every lock.

By default it is refitted from the public O*NET archive. Training is seeded and single
threaded, but processors round differently, so only some computers repeat the published
weights exactly. The others use --pack with the file written by scripts/pack_model.py, or
--local to keep their own fit of the same recipe, which the application then labels as local.
Committed locks are read, compared and never written.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "ml/locks/model.json"
MODEL = ROOT / "storage/model"
ARCHIVE = ROOT / "data/raw/db_31_0_text.zip"
CATALOGUE = ROOT / "data/processed/onet-31.0"
# The generation identity covers the original acquisition date, so the replay must reuse it.
RETRIEVED = "2026-12-23"
PREFIX = "Career-Compass/"
# Names inside a pack never change, so every pack made for CC-SK10 still works.
PLACES = {
    "private/cc-sk10/model.safetensors": "storage/model/model.safetensors",
    "private/cc-sk10/mapping.json": "storage/model/mapping.json",
    "private/cc-sk4/context.json.gz": "data/processed/context.json.gz",
}
DIFFERENT = """This computer rounds some sums differently, so it cannot repeat the published model.
Nothing was kept. Use the prepared pack instead:
  python -m scripts.restore_model --pack Career-Compass-CC-SK10-offline-assets.zip
Without a pack, train the same recipe here. Rankings can then differ slightly:
  python -m scripts.restore_model --local
See docs/data.md."""
# Largest accepted gap to the published development score. The three seeds differ by .003.
CLOSE = 0.005


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def complete(path, digest):
    return path.is_file() and sha(path) == digest


def place(target, content):
    """Write beside the target first, so a stopped run never leaves half a file under its name."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".partial")
    partial.write_bytes(content)
    os.replace(partial, target)


def locked():
    return json.loads(LOCK.read_bytes())


def download():
    from urllib.request import urlopen

    from scripts.import_onet import ARCHIVE_SHA256, SOURCE_URL

    if not ARCHIVE.exists():
        with urlopen(SOURCE_URL, timeout=60) as response:
            data = response.read(64_000_000)
        if sha256(data).hexdigest() != ARCHIVE_SHA256:
            raise SystemExit("Downloaded archive does not match the pinned O*NET 31.0 digest.")
        place(ARCHIVE, data)
    if sha(ARCHIVE) != ARCHIVE_SHA256:
        raise SystemExit(f"{ARCHIVE} is not the pinned O*NET 31.0 file. Delete it and run again.")


def ranker(local=False):
    """Refit only the selected model. Its digest must equal the published checkpoint.

    A local fit may round differently, but it must rank development careers equally well.
    """
    import torch
    from safetensors.torch import save

    from ml import train
    from ml.data import load, private_write
    from ml.embeddings import embed

    torch.set_num_threads(1)
    lock = locked()
    MODEL.parent.mkdir(exist_ok=True)
    # Work beside the final folder, so a computer that cannot repeat the fit leaves nothing.
    with TemporaryDirectory(prefix=".restore-", dir=MODEL.parent) as folder:
        staged = Path(folder) / "model"
        staged.mkdir()
        train.MODEL = staged
        panel = load()
        state, stats = embed(panel)
        private_write(staged / "graph.safetensors", save(state))
        same = sha(staged / "graph.safetensors") == lock["graph"] and stats == lock["embedding"]
        if not (same or local):
            raise SystemExit("Graph embeddings differ from the lock.\n" + DIFFERENT)
        arm, seed = lock["selected"].split(".")[0].split("-")
        record = train.fit(panel, state, arm, int(seed))
        published = next(r for r in lock["runs"] if r["file"] == lock["selected"])
        if record != published and not local:
            raise SystemExit("The ranker differs from the lock.\n" + DIFFERENT)
        if abs(record["mean"] - published["mean"]) > CLOSE:
            raise SystemExit("The local fit does not rank as well as the published model.")
        shutil.copyfile(staged / lock["selected"], staged / "model.safetensors")
        meta = dict(generation=panel.generation, codes=panel.codes, nodes=panel.nodes)
        private_write(staged / "mapping.json", json.dumps(meta).encode())
        if record["sha256"] != lock["checkpoint"]:
            own = dict(checkpoint=record["sha256"], development=record["mean"])
            private_write(staged / "local.json", json.dumps(own).encode())
        os.replace(staged, MODEL)


def child(label, *args):
    start = time.perf_counter()
    done = subprocess.run(
        [sys.executable, "-m", *args],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env=dict(os.environ, PYTHONUTF8="1"),
    )
    if done.returncode and DIFFERENT in done.stderr:
        raise SystemExit(done.stderr.strip())
    if done.returncode:
        raise SystemExit(f"{label} failed\n{done.stdout[-1500:]}\n{done.stderr[-3000:]}")
    print(f"{label:<34}{time.perf_counter() - start:7.1f} s", flush=True)


def expected_model():
    """The published checkpoint, or the one this computer trained and recorded."""
    own = MODEL / "local.json"
    return json.loads((own if own.exists() else LOCK).read_bytes())["checkpoint"]


def current(local=False):
    lock = locked()
    folder = MODEL
    if (folder / "local.json").exists() and not local:
        raise SystemExit(f"{folder} holds a model trained here. Use --local, or move it aside.")
    if complete(folder / "model.safetensors", expected_model()) and complete(
        folder / "mapping.json", lock["mapping"]
    ):
        return
    if folder.exists():
        raise SystemExit(f"{folder} holds different or partial files. Move it aside first.")
    # A fresh interpreter, so nothing else touches the random seeds.
    name = "local" if local else "published"
    child("Graph embeddings and ranker", "scripts.restore_model", "--fit", name)


def packed(archive, name, limit=256_000_000):
    """One known file. Nothing else in the pack is read, so its paths are never trusted."""
    try:
        if archive.getinfo(PREFIX + name).file_size > limit:
            raise SystemExit(f"{name} in the pack is too large.")
        return archive.read(PREFIX + name)
    except (KeyError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"The pack is damaged or has no {name}.") from exc


def unpack(path):
    """Place a prepared pack. Each file is checked against this repository before it is written."""
    from backend.app.services import context_graph

    lock = locked()
    folder = f"data/processed/onet-31.0/{context_graph.GEN}"
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"Cannot open the pack {path}.") from exc
    with archive:
        manifest = packed(archive, f"{folder}/manifest.json")
        if sha256(manifest).hexdigest() != context_graph.GEN:
            raise SystemExit("The pack holds a different catalogue.")
        catalogue = json.loads(manifest)["outputs"]["catalogue.jsonl"]["sha256"]
        wanted = {
            "private/cc-sk10/model.safetensors": lock["checkpoint"],
            "private/cc-sk10/mapping.json": lock["mapping"],
            f"{folder}/manifest.json": context_graph.GEN,
            f"{folder}/catalogue.jsonl": catalogue,
        }
        files = {name: packed(archive, name) for name in wanted}
        for name, digest in wanted.items():
            if sha256(files[name]).hexdigest() != digest:
                raise SystemExit(f"{name} in the pack does not match this version of the project.")
        name = "private/cc-sk4/context.json.gz"
        files[name] = packed(archive, name)
        try:
            context_graph.unpack(files[name])
        except ValueError as exc:
            raise SystemExit(f"{name} in the pack does not match this version.") from exc
    pointer = {"generation": context_graph.GEN, "manifest_sha256": context_graph.GEN}
    # Last, so a stopped copy is never treated as a finished catalogue.
    files["data/processed/onet-31.0/CURRENT.json"] = json.dumps(pointer).encode()
    for name, content in files.items():
        target = ROOT / PLACES.get(name, name)
        if target.exists():
            # The packed graph and the pointer may be written differently, so verify() checks
            # their content instead.
            if target.read_bytes() != content and target.suffix != ".gz" and name in wanted:
                raise SystemExit(f"{target} holds a different file. Move it aside first.")
            continue
        place(target, content)


def verify():
    from backend.app.repositories.catalogue import CatalogueRepository
    from backend.app.services import context_graph

    lock = locked()
    for name, digest in (
        ("model.safetensors", expected_model()),
        ("mapping.json", lock["mapping"]),
    ):
        path = MODEL / name
        if not complete(path, digest):
            raise SystemExit(f"{path} does not match its lock.")
        own = "" if digest in lock.values() else " (trained on this computer)"
        print(f"verified {digest[:16]}  {path.relative_to(ROOT).as_posix()}{own}")
    try:
        context_graph.unpack(context_graph.FILE.read_bytes())
        if CatalogueRepository(CATALOGUE).snapshot().generation != context_graph.GEN:
            raise ValueError
    except Exception as exc:
        raise SystemExit("The catalogue or context graph does not match its record.") from exc
    graph = context_graph.FILE.relative_to(ROOT).as_posix()
    print(f"verified {context_graph.CONTENT[:16]}  {graph}")
    print(f"verified {context_graph.GEN[:16]}  data/processed/onet-31.0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", choices=["published", "local"], help=argparse.SUPPRESS)
    parser.add_argument("--pack", type=Path, metavar="ZIP", help="Use a prepared pack, offline")
    parser.add_argument(
        "--local", action="store_true", help="Keep this computer's own fit if it cannot repeat ours"
    )
    args = parser.parse_args()
    if args.fit:
        return ranker(local=args.fit == "local")
    if args.pack:
        if args.local:
            parser.error("--pack places a finished model, so nothing is trained")
        unpack(args.pack)
        return verify()
    download()
    if not (CATALOGUE / "CURRENT.json").exists():
        child("Occupation catalogue", "scripts.import_onet", "--retrieved-at", RETRIEVED)
    child("Occupational context graph", "ml.graph")
    current(args.local)
    verify()


if __name__ == "__main__":
    main()
