"""Pack the served model for a machine that cannot rebuild it. Local file only, no upload.

Place it with scripts/restore_model.py --pack. Every path is on a fixed allowlist of public
assets.
"""

import hashlib
import json
import os
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.app.core.config import PROJECT_ROOT
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services.ranking.skills import ROOT as CURRENT
from backend.app.services.ranking.skills import checked


def main():
    os.umask(0o077)
    catalogue = PROJECT_ROOT / "data/processed/onet-31.0"
    snapshot = CatalogueRepository(catalogue).snapshot()
    label = "CC-SK10"
    root = CURRENT
    docs = PROJECT_ROOT / "docs/skill_model"
    lock = json.loads((docs / "sk10/lock.json").read_bytes())
    checkpoint = "model.safetensors"
    sha = lock["checkpoint"]
    mapping = json.loads(checked(root / "mapping.json", lock["mapping"]))
    assert mapping["generation"] == snapshot.generation and len(mapping["codes"]) == 920
    folder = catalogue / snapshot.generation
    manifest = json.loads((folder / "manifest.json").read_bytes())
    target = PROJECT_ROOT / f"artifacts/Career-Compass-{label}-offline-assets.zip"
    target.parent.mkdir(exist_ok=True)
    prefix = "Career-Compass/"
    if target.exists():
        raise SystemExit(f"{target} already exists. Move it aside to write a new pack.")
    hashes = {}
    with zipfile.ZipFile(target, "x", compression=zipfile.ZIP_DEFLATED) as archive:

        def add(path, content):
            hashes[path] = hashlib.sha256(content).hexdigest()
            archive.writestr(prefix + path, content)
            return hashes[path]

        from backend.app.services.context_graph import FILE, unpack

        unpack(FILE.read_bytes())
        for path, expected in (
            (FILE, hashlib.sha256(FILE.read_bytes()).hexdigest()),
            (root / checkpoint, sha),
            (root / "mapping.json", lock["mapping"]),
            (folder / "manifest.json", snapshot.generation),
            (folder / "catalogue.jsonl", manifest["outputs"]["catalogue.jsonl"]["sha256"]),
        ):
            if (
                path.resolve() != path
                or add(path.relative_to(PROJECT_ROOT).as_posix(), path.read_bytes()) != expected
            ):
                raise ValueError("Asset mismatch")
        add(
            "data/processed/onet-31.0/CURRENT.json",
            json.dumps(
                {"generation": snapshot.generation, "manifest_sha256": snapshot.generation}
            ).encode(),
        )
        add(
            f"{label}-attribution.txt",
            (
                snapshot.attribution
                + "\n"
                + manifest["license_terms_url"]
                + "\nhttps://creativecommons.org/licenses/by/4.0/\n"
                "Career Compass filtered, mapped and embedded public occupational "
                "observations to train an occupation ranker. No endorsement implied.\n"
            ).encode(),
        )
        archive.writestr(
            prefix + f"{label}.sha256", "".join(f"{v}  {k}\n" for k, v in hashes.items())
        )
    with zipfile.ZipFile(target) as archive, TemporaryDirectory() as work:
        assert archive.testzip() is None and archive.namelist() == [
            prefix + n for n in [*hashes, f"{label}.sha256"]
        ]
        for name, digest in hashes.items():
            assert hashlib.sha256(archive.read(prefix + name)).hexdigest() == digest
        archive.extractall(work)
        restored = CatalogueRepository(Path(work) / prefix / "data/processed/onet-31.0").snapshot()
        assert restored.generation == snapshot.generation and len(restored.summaries) == 1016
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_bytes(f"{digest}  {target.name}\n".encode())
    print(target.name, digest)


if __name__ == "__main__":
    main()
