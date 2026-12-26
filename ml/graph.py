"""Add knowledge areas, tasks and detailed activities to the occupational graph.

The catalogue already holds skills, interests, work activities and software. This reads the
remaining public O*NET tables, keeps the source row of every fact and checks the result.
"""

import gzip
import json
import os
from collections import Counter, defaultdict
from hashlib import sha256
from zipfile import ZipFile

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services.context_graph import (
    CONTENT,
    FILE,
    GEN,
    TYPES,
    VERSION,
    canonical,
    unpack,
)
from backend.app.services.graph_service import graph_from_snapshot

LOCK = PROJECT_ROOT / "ml/locks/graph.json"


def build(snapshot):
    path = PROJECT_ROOT / "data/raw/db_31_0_text.zip"
    assert (
        snapshot.generation == GEN
        and sha256(path.read_bytes()).hexdigest() == snapshot.source.archive_sha256
    )
    z = ZipFile(path)
    counts = {}

    def read(name):
        lines = z.read("db_31_0_text/" + name + ".txt").decode("utf-8-sig").splitlines()
        counts[name] = len(lines) - 1
        for no, line in enumerate(lines[1:], 2):
            fields = line.split("\t")
            assert len(fields) == len(lines[0].split("\t"))
            yield no, fields

    scales = {a[0]: a[2:] for _, a in read("Scales Reference")}
    assert scales["IM"] == ["1", "5"] and scales["RL"] == ["0", "100"]
    nodes = {}
    rows = {k: [] for k in sorted(snapshot.offsets)}
    coverage = defaultdict(set)
    rel = Counter()

    def add(kind, code, key, text, file, no, date=None, **props):
        uid = kind + ":" + key
        n = dict(kind=kind, name=text)
        assert nodes.setdefault(uid, n) == n
        rows[code].append(
            dict(key=uid, source_file=file + ".txt", source_row=no, date=date, **props)
        )
        rel[TYPES[kind]] += 1
        coverage[kind].add(code)

    def rating(a):
        return dict(
            scale_id=a[3],
            value=float(a[4]),
            n=a[5],
            standard_error=a[6],
            lower=a[7],
            upper=a[8],
            recommend_suppress=a[9],
            not_relevant=a[10],
            domain_source=a[-1],
        )

    for no, a in read("Knowledge"):
        if a[3] == "IM":
            assert 1 <= float(a[4]) <= 5
            add("Knowledge", *a[:3], "Knowledge", no, a[-2], **rating(a))
    tasks = set()
    for no, a in read("Task Statements"):
        tasks.add((a[0], a[1]))
        add(
            "Task",
            *a[:3],
            "Task Statements",
            no,
            a[-2],
            task_type=a[3],
            respondents=a[4],
            domain_source=a[-1],
        )
    names = {a[2]: (a[3], no) for no, a in read("GWAs to IWAs to DWAs")}
    for no, a in read("Tasks to DWAs"):
        assert tuple(a[:2]) in tasks
        text, label_row = names[a[2]]
        add(
            "DWA",
            a[0],
            a[2],
            text,
            "Tasks to DWAs",
            no,
            a[-2],
            task_id=a[1],
            label_row=label_row,
            domain_source=a[-1],
        )
    zones = {a[0]: (a[1], no) for no, a in read("Job Zone Reference")}
    for no, a in read("Job Zones"):
        text, label_row = zones[a[1]]
        add(
            "JobZone",
            a[0],
            a[1],
            text,
            "Job Zones",
            no,
            a[-2],
            label_row=label_row,
            domain_source=a[-1],
        )
    cats = {a[3]: (a[4], no) for no, a in read("Education Categories") if a[2] == "RL"}
    for no, a in read("Education"):
        if a[3] == "RL":
            text, label_row = cats[a[4]]
            assert 0 <= float(a[5]) <= 100
            add(
                "Education",
                a[0],
                a[4],
                text,
                "Education",
                no,
                a[-2],
                label_row=label_row,
                **rating(a[:4] + a[5:11] + ["n/a"] + a[11:]),
            )
    titles = {s.occupation_id: s.title for s in snapshot.summaries}
    for no, a in read("Related Occupations"):
        add(
            "Occupation",
            a[0],
            a[1],
            titles[a[1]],
            "Related Occupations",
            no,
            tier=a[2],
            position=int(a[3]),
        )
    for no, a in read("Occupation Data"):
        add("Family", a[0], a[0][:2], "SOC " + a[0][:2], "Occupation Data", no, derived=True)
    for f in (
        "Training and Experience",
        "Training and Experience Categories",
        "Task Ratings",
        "Career Interest Types",
        "Specific Interest Areas",
    ):
        list(read(f))
    z.close()
    base = graph_from_snapshot(snapshot)
    kinds = Counter(n["kind"] for n in nodes.values() if n["kind"] != "Occupation")
    data = dict(version=VERSION, nodes=nodes, rows=rows)
    content = canonical(data)
    if sha256(content).hexdigest() != CONTENT:
        raise SystemExit("The context graph differs from the recorded one. Do not serve it.")
    raw = gzip.compress(content, mtime=0)
    report = dict(
        version=VERSION,
        sha256=sha256(raw).hexdigest(),
        archive=snapshot.source.archive_sha256,
        files=counts,
        kinds=kinds,
        edges=rel,
        coverage={k: len(v) for k, v in coverage.items()},
        before=base.report(),
        after=dict(
            nodes=len(base.nodes) + sum(kinds.values()),
            relationships=len(base.relationships) + sum(rel.values()),
        ),
    )
    # The packed digest depends on the operating system. The content was checked above.
    recorded = json.loads(LOCK.read_bytes())
    assert json.loads(json.dumps(report)) | {"sha256": recorded["sha256"]} == recorded
    FILE.parent.mkdir(exist_ok=True, parents=True)
    if FILE.exists():
        unpack(FILE.read_bytes())
    else:
        # A stopped run must not leave half a file under the final name.
        partial = FILE.with_name(FILE.name + ".partial")
        partial.write_bytes(raw)
        os.replace(partial, FILE)
    print(report["after"])


if __name__ == "__main__":
    build(CatalogueRepository(get_settings().catalogue_path).snapshot())
