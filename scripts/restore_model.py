"""Rebuild the deployed ranker from the public O*NET archive and verify every lock.

Training is seeded and single threaded, so weights can be regenerated instead of
distributed. Committed locks are read, compared and never written. Any difference fails.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/skill_model"
PRIVATE = ROOT / "private"
ARCHIVE = ROOT / "data/raw/db_31_0_text.zip"
CATALOGUE = ROOT / "data/processed/onet-31.0"
# The generation identity covers the original acquisition date, so the replay must reuse it.
RETRIEVED = "2026-12-23"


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


def ranker():
    """Refit only the selected model. Its digest must equal the published checkpoint."""
    import torch
    from safetensors.torch import save

    from ml.representations import private_write
    from ml.sk10.data import WORK, load
    from ml.sk10.train import embed, fit

    torch.set_num_threads(1)
    lock = read("sk10/lock.json")
    WORK.mkdir(mode=0o700, parents=True)
    panel = load()
    state, stats = embed(panel)
    private_write(WORK / "graph.safetensors", save(state))
    if sha(WORK / "graph.safetensors") != lock["graph"] or stats != lock["embedding"]:
        raise SystemExit("Replayed graph embeddings differ from the lock. Do not serve them.")
    arm, seed = lock["selected"].split(".")[0].split("-")
    record = fit(panel, state, arm, int(seed))
    if record != next(r for r in lock["runs"] if r["file"] == lock["selected"]):
        raise SystemExit("Replayed ranker differs from the lock. Do not serve it.")
    shutil.copyfile(WORK / lock["selected"], WORK / "model.safetensors")
    meta = dict(generation=panel.generation, codes=panel.codes, nodes=panel.nodes)
    private_write(WORK / "mapping.json", json.dumps(meta).encode())


def stage(name):
    """Run one training stage in a fresh interpreter so global seeds stay isolated."""
    if name == "sk10":
        ranker()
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
        [sys.executable, "-m", *args], cwd=ROOT, capture_output=True, text=True, env=os.environ
    )
    if done.returncode:
        raise SystemExit(f"{label} failed\n{done.stdout[-1500:]}\n{done.stderr[-3000:]}")
    print(f"{label:<34}{time.perf_counter() - start:7.1f} s", flush=True)


def absent(folder):
    if folder.exists():
        raise SystemExit(f"{folder} holds different or partial files. Move it aside first.")


def current():
    lock = read("sk10/lock.json")
    folder = PRIVATE / "cc-sk10"
    if complete(folder / "model.safetensors", lock["checkpoint"]) and complete(
        folder / "mapping.json", lock["mapping"]
    ):
        return
    absent(folder)
    child("Graph embeddings and ranker", "scripts.restore_model", "--stage", "sk10")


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


def verify(with_baseline):
    lock = read("sk10/lock.json")
    expected = [
        (PRIVATE / "cc-sk10/model.safetensors", lock["checkpoint"]),
        (PRIVATE / "cc-sk10/mapping.json", lock["mapping"]),
        (PRIVATE / "cc-sk4/context.json.gz", read("sk4/graph.json")["sha256"]),
    ]
    if with_baseline:
        head = read("sk3/lock.json")
        expected += [
            (PRIVATE / "cc-sk3/joint.safetensors", head["checkpoint"]),
            (PRIVATE / "cc-sk3/mapping.json", head["mapping"]),
        ]
    for path, digest in expected:
        if not complete(path, digest):
            raise SystemExit(f"{path} does not match its lock.")
        print(f"verified {digest[:16]}  {path.relative_to(ROOT)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["sk10", "sk3.data", "sk3.fit"], help=argparse.SUPPRESS)
    parser.add_argument("--baseline", action="store_true", help="Also rebuild CC-SK4")
    args = parser.parse_args()
    if args.stage:
        return stage(args.stage)
    download()
    if not (CATALOGUE / "CURRENT.json").exists():
        child("Occupation catalogue", "scripts.import_onet", "--retrieved-at", RETRIEVED)
    child("Occupational context graph", "ml.sk4.build")
    with ThreadPoolExecutor(2) as pool:
        jobs = [pool.submit(current)] + ([pool.submit(baseline)] if args.baseline else [])
        for job in jobs:
            job.result()
    verify(args.baseline)


if __name__ == "__main__":
    main()
