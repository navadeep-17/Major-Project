"""Immutable public O*NET 31.0 overlay. Only public observations, loaded locally."""

import gzip
import json
import zlib
from functools import lru_cache
from hashlib import sha256
from io import BytesIO

from backend.app.core.config import PROJECT_ROOT
from backend.app.repositories.occupation_facts import OccupationFact

DOC = PROJECT_ROOT / "docs/skill_model/sk4"
WORK = PROJECT_ROOT / "private/cc-sk4"
FILE = WORK / "context.json.gz"
GEN = "9cbedaf6d58a7e1df82a9f61e0416ccbfb9197aaf99f3dbad4695c2ac515b5bd"
VERSION = "onet-context-v1:" + GEN
# Of the unpacked JSON. A gzip header names the operating system that wrote it, so the packed
# digest in graph.json only repeats on macOS.
CONTENT = "fb8641839c8ff4d7e9c53c59143e44941eada3a030b530f2cc0bc5749827a0ef"
LIMIT = 32_000_000
TYPES = {
    "Knowledge": "HAS_KNOWLEDGE",
    "Task": "PERFORMS_TASK",
    "DWA": "MAPS_TO_DWA",
    "JobZone": "IN_JOB_ZONE",
    "Education": "REPORTS_EDUCATION",
    "Family": "SOC_PREFIX",
    "Occupation": "RELATED_TO",
}


def canonical(z):
    return json.dumps(z, sort_keys=True, separators=(",", ":")).encode()


def unpack(raw):
    """The verified JSON bytes inside a packed graph, whichever system packed it."""
    try:
        with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
            content = stream.read(LIMIT + 1)
    except (OSError, EOFError, zlib.error) as exc:
        raise ValueError("Corrupt context graph") from exc
    if len(content) > LIMIT or sha256(content).hexdigest() != CONTENT:
        raise ValueError("Corrupt context graph")
    return content


@lru_cache(maxsize=1)
def _load(stamp):
    z = json.loads(unpack(FILE.read_bytes()))
    if z["version"] != VERSION:
        raise ValueError("Context version mismatch")
    return z


def graph():
    if FILE.is_symlink():
        raise ValueError("Invalid context path")
    stat = FILE.stat()
    return _load((stat.st_ino, stat.st_size, stat.st_ctime_ns))


def available(row):
    return row.get("recommend_suppress") != "Y" and row.get("not_relevant") != "Y"


def unique(z, code):
    seen = set()
    for r in z["rows"][code]:
        if r["key"] in seen or not available(r):
            continue
        seen.add(r["key"])
        yield r, z["nodes"][r["key"]]


def facts(snapshot, code):
    if snapshot.generation != GEN:
        return
    for r, n in unique(graph(), code):
        kind = n["kind"]
        if kind not in ("Knowledge", "Task", "DWA", "JobZone", "Education"):
            continue
        text = n["name"]
        if kind == "Education":
            if r["value"] <= 0:
                continue
            text = f"Education response share {r['value']:g}% — {text}"
        if kind == "JobZone":
            text = f"Typical preparation group — {text}"
        yield OccupationFact(
            text,
            kind.lower() + ".name",
            r["source_file"],
            r["source_row"],
            r["key"],
            r["date"],
            r.get("scale_id"),
            r.get("value"),
            0,
            frozenset(),
        )


def zone_reference(row, node):
    """O*NET 31.0 Job Zone Reference, USDOL/ETA CC BY 4.0. See docs/reuse.md."""
    from pathlib import Path

    raw = Path(__file__).with_name("job_zones.json").read_bytes()
    if (
        sha256(raw).hexdigest()
        != "4d8360cb8f0161049ff5b63055f841fefc44546a27978d16125a4807a0255206"
    ):
        raise ValueError("Unverified Job Zone reference")
    label = row["label_row"]
    zone = json.loads(raw).get(str(label))
    if not zone or zone["name"] != node["name"]:
        raise ValueError("Inconsistent Job Zone")
    return dict(**zone, row=label)
