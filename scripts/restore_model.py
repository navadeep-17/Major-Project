"""Restore the deployed ranker and verify every lock.

By default it is refitted from the public O*NET archive. Training is seeded and single
threaded, but processors round differently, so only some computers repeat the published
weights exactly. The others use --pack with the file written by scripts/model_assets.py, or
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
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/skill_model"
PRIVATE = ROOT / "private"
ARCHIVE = ROOT / "data/raw/db_31_0_text.zip"
CATALOGUE = ROOT / "data/processed/onet-31.0"
# The generation identity covers the original acquisition date, so the replay must reuse it.
RETRIEVED = "2026-12-23"
PREFIX = "Career-Compass/"
DIFFERENT = """This computer rounds some sums differently, so it cannot repeat the published model.
Nothing was kept. Use the prepared pack instead:
  python -m scripts.restore_model --pack Career-Compass-CC-SK10-offline-assets.zip
Without a pack, train the same recipe here. Rankings can then differ slightly:
  python -m scripts.restore_model --local
See docs/skill_model/restore.md."""
# Largest accepted gap to the published development score. The three seeds differ by .003.
CLOSE = 0.005


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def complete(path, digest):
    return path.is_file() and sha(path) == digest


def read(name):
    return json.loads((DOC / name).read_bytes())


def untimed(value):
    """Wall-clock seconds are the only recorded field expected to change."""
    if isinstance(value, dict):
        return {k: untimed(v) for k, v in value.items() if k != "seconds"}
    return [untimed(v) for v in value] if isinstance(value, list) else value


def compare(name, record):
    if untimed(json.loads(json.dumps(record))) != untimed(read(f"sk3/{name}")):
        raise SystemExit(f"Replayed {name} differs from the committed lock. Do not serve it.")


def download():
    from urllib.request import urlopen

    from scripts.import_onet import ARCHIVE_SHA256, SOURCE_URL

    if not ARCHIVE.exists():
        with urlopen(SOURCE_URL, timeout=60) as response:
            data = response.read(64_000_000)
        if sha256(data).hexdigest() != ARCHIVE_SHA256:
            raise SystemExit("Downloaded archive does not match the pinned O*NET 31.0 digest.")
        ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVE.write_bytes(data)
    if sha(ARCHIVE) != ARCHIVE_SHA256:
        raise SystemExit("The local archive does not match the pinned O*NET 31.0 digest.")


def ranker(local=False):
    """Refit only the selected model. Its digest must equal the published checkpoint.

    A local fit may round differently, but it must rank development careers equally well.
    """
    import torch
    from safetensors.torch import save

    from ml.representations import private_write
    from ml.sk10 import train
    from ml.sk10.data import WORK, load

    torch.set_num_threads(1)
    lock = read("sk10/lock.json")
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    # Work beside the final folder, so a computer that cannot repeat the fit leaves nothing.
    with TemporaryDirectory(prefix=".restore-", dir=PRIVATE) as folder:
        staged = Path(folder) / "model"
        staged.mkdir()
        train.WORK = staged
        panel = load()
        state, stats = train.embed(panel)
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
        os.replace(staged, WORK)


def stage(name):
    """Run one training stage in a fresh interpreter so global seeds stay isolated."""
    if name in ("sk10", "sk10.local"):
        ranker(local=name == "sk10.local")
    elif name == "sk3.data":
        from ml.sk3 import data

        data.write = compare
        data.main()
    elif name == "sk3.fit":
        from ml.sk3 import fit

        fit.write = compare
        fit.main()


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


def absent(folder):
    if folder.exists():
        raise SystemExit(f"{folder} holds different or partial files. Move it aside first.")


def expected_model():
    """The published checkpoint, or the one this computer trained and recorded."""
    own = PRIVATE / "cc-sk10/local.json"
    return json.loads((own if own.exists() else DOC / "sk10/lock.json").read_bytes())["checkpoint"]


def current(local=False):
    lock = read("sk10/lock.json")
    folder = PRIVATE / "cc-sk10"
    if (folder / "local.json").exists() and not local:
        raise SystemExit(f"{folder} holds a model trained here. Use --local, or move it aside.")
    if complete(folder / "model.safetensors", expected_model()) and complete(
        folder / "mapping.json", lock["mapping"]
    ):
        return
    absent(folder)
    name = "sk10.local" if local else "sk10"
    child("Graph embeddings and ranker", "scripts.restore_model", "--stage", name)


def baseline():
    """CC-SK4, needed only to repeat the comparison study."""
    lock = read("lock.json")
    masked = PRIVATE / "cc-sk1/masked"
    done = all(complete(masked / r["file"], r["sha256"]) for r in lock["runs"])
    if not (done and complete(masked / "mapping.json", lock["mapping"])):
        absent(masked)
        child("CC-SK1 split", "ml.skills.data")
        child("CC-SK1 embeddings and rankers", "ml.skills.study")
    child("CC-SK2 development partition", "ml.sk2.split")
    head = read("sk3/lock.json")
    folder = PRIVATE / "cc-sk3"
    if not complete(folder / "joint.safetensors", head["checkpoint"]):
        absent(folder)
        child("CC-SK3 probes and controls", "scripts.restore_model", "--stage", "sk3.data")
        child("CC-SK3 evidence head", "scripts.restore_model", "--stage", "sk3.fit")
    if not (folder / "mapping.json").exists():
        shutil.copyfile(masked / "mapping.json", folder / "mapping.json")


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

    lock = read("sk10/lock.json")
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
        target = ROOT / name
        if target.exists():
            # The packed graph and the pointer may be written differently, so verify() checks
            # their content instead.
            if target.read_bytes() != content and target.suffix != ".gz" and name in wanted:
                raise SystemExit(f"{target} holds a different file. Move it aside first.")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".partial")
        partial.write_bytes(content)
        os.replace(partial, target)


def verify(with_baseline):
    from backend.app.repositories.catalogue import CatalogueRepository
    from backend.app.services import context_graph

    lock = read("sk10/lock.json")
    expected = [
        (PRIVATE / "cc-sk10/model.safetensors", expected_model()),
        (PRIVATE / "cc-sk10/mapping.json", lock["mapping"]),
    ]
    known = []
    if with_baseline:
        head = read("sk3/lock.json")
        known = [head["checkpoint"], head["mapping"]]
        expected += [
            (PRIVATE / "cc-sk3/joint.safetensors", head["checkpoint"]),
            (PRIVATE / "cc-sk3/mapping.json", head["mapping"]),
        ]
    for path, digest in expected:
        if not complete(path, digest):
            raise SystemExit(f"{path} does not match its lock.")
        own = " (trained on this computer)" if digest not in (*lock.values(), *known) else ""
        print(f"verified {digest[:16]}  {path.relative_to(ROOT).as_posix()}{own}")
    try:
        context_graph.unpack(context_graph.FILE.read_bytes())
        if CatalogueRepository(CATALOGUE).snapshot().generation != context_graph.GEN:
            raise ValueError
    except Exception as exc:
        raise SystemExit("The catalogue or context graph does not match its record.") from exc
    print(f"verified {context_graph.CONTENT[:16]}  private/cc-sk4/context.json.gz")
    print(f"verified {context_graph.GEN[:16]}  data/processed/onet-31.0")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--stage", choices=["sk10", "sk10.local", "sk3.data", "sk3.fit"], help=argparse.SUPPRESS
    )
    parser.add_argument("--baseline", action="store_true", help="Also rebuild CC-SK4")
    parser.add_argument("--pack", type=Path, metavar="ZIP", help="Use a prepared pack, offline")
    parser.add_argument(
        "--local", action="store_true", help="Keep this computer's own fit if it cannot repeat ours"
    )
    args = parser.parse_args()
    if args.stage:
        return stage(args.stage)
    if args.pack:
        if args.baseline or args.local:
            parser.error("--pack places a finished model, so nothing is trained")
        unpack(args.pack)
        return verify(False)
    download()
    if not (CATALOGUE / "CURRENT.json").exists():
        child("Occupation catalogue", "scripts.import_onet", "--retrieved-at", RETRIEVED)
    child("Occupational context graph", "ml.sk4.build")
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(current, args.local)] + (
            [pool.submit(baseline)] if args.baseline else []
        )
        for job in jobs:
            job.result()
    verify(args.baseline)


if __name__ == "__main__":
    main()
