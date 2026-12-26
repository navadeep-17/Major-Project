"""Intervals, provenance and private report files for the résumé extraction study."""

import hashlib
import json
import platform
import random
import statistics
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from backend.app.core.config import PROJECT_ROOT


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def root_path(value):
    path = Path(value).expanduser()
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def require(condition):
    if not condition:
        raise ValueError("Study contract not satisfied")


def private_folder(path):
    folder = root_path(path)
    require(
        folder.is_relative_to(PROJECT_ROOT / "private") or not folder.is_relative_to(PROJECT_ROOT)
    )
    return folder


SEED = 42
REPLICATES = 1000


def interval(values):
    values = [float(v) for v in values if v is not None]
    n = len(values)
    result = {"n": n, "mean": statistics.fmean(values) if n else None, "ci95": None}
    if n > 1:
        rng = random.Random(SEED)
        means = sorted(statistics.fmean(rng.choices(values, k=n)) for _ in range(REPLICATES))
        result["ci95"] = [means[24], means[974]]
    return result


def provenance():
    versions = {}
    for package in (
        "torch",
        "sentence-transformers",
        "chromadb",
        "numpy",
        "pydantic",
    ):
        try:
            versions[package] = version(package)
        except PackageNotFoundError:
            pass
    files = sorted(
        p
        for folder in ("evaluation", "backend/app", "ml")
        for p in (PROJECT_ROOT / folder).rglob("*.py")
    )
    return {
        "python": platform.python_version(),
        "platform": platform.system(),
        "machine": platform.machine(),
        "packages": versions,
        "protocol_sha256": sha256(Path(__file__).with_name("extraction.md").read_bytes()),
        "code_sha256": sha256(
            b"".join(str(p.relative_to(PROJECT_ROOT)).encode() + p.read_bytes() for p in files)
        ),
        "bootstrap": {
            "seed": SEED,
            "replicates": REPLICATES,
            "interval": "95% percentile, omitted for n<2",
        },
    }


def write_report(output, report, table):
    target = root_path(output)
    if target.parent != PROJECT_ROOT / "evaluation/results" or target.exists():
        raise ValueError("Choose a new directory under evaluation/results")
    payload = json.dumps({**provenance(), **report}, indent=2, allow_nan=False)
    target.parent.mkdir(exist_ok=True)
    target.mkdir(mode=0o700)
    (target / "report.json").write_text(payload + "\n", encoding="utf-8", newline="\n")
    (target / "report.md").write_text(
        table
        + "\n\n## Limitations\n\n"
        + report["limitations"]
        + "\n\nSee report.json for provenance, denominators and intervals.\n",
        encoding="utf-8",
        newline="\n",
    )
