"""New public context probes. No fitting or historical evaluation access."""

import json
import random

import torch
from safetensors.torch import load_file

from backend.app.services.context_graph import DOC, WORK, graph
from backend.app.services.context_rank import strengths
from ml.representations import private_write
from ml.sk2.pretrain import development
from ml.sk2.source import sha
from ml.sk3.data import WORK as SK3
from ml.sk3.model import restore
from ml.sk3.report import top
from ml.sk4.context import adjustment
from ml.skills.study import ranks


def load():
    torch.set_num_threads(1)
    lock = json.loads((DOC.parent / "sk3/lock.json").read_bytes())
    assert (
        sha(SK3 / "joint.safetensors") == lock["checkpoint"]
        and sha(SK3 / "mapping.json") == lock["mapping"]
    )
    return restore(load_file(SK3 / "joint.safetensors")), json.loads(
        (SK3 / "mapping.json").read_bytes()
    )


def draw(d):
    z = graph()
    cols = strengths()
    rng = random.Random(4401)
    codes = d["codes"]
    jobs = list(range(len(codes)))
    rng.shuffle(jobs)
    terms = [[] for _ in jobs]
    for j, r, i, *_ in d["train"]:
        if r in (2, 3, 5):
            terms[j].append(i)
    seen = set()
    parts = [[], []]
    for pos, j in enumerate(jobs):
        k = []
        a = []
        for row in z["rows"][codes[j]]:
            key = row["key"]
            if key.startswith("Knowledge:") and cols[key].get(codes[j], (0,))[0] >= 0.625:
                k.append(key)
            if key.startswith("DWA:") and len(cols[key]) >= 3:
                a.append(key)
        if len(terms[j]) < 4 or not k or not a:
            continue
        x = rng.sample(terms[j], 4)
        if tuple(sorted(x)) in seen:
            continue
        seen.add(tuple(sorted(x)))
        parts[int(pos >= 460)].append([j, x, rng.choice(k), rng.choice(sorted(set(a)))])
    return parts


def inputs(rows, codes):
    x = torch.tensor([r[1] for r in rows])
    y = torch.tensor([r[0] for r in rows])

    def channel(role, i):
        return torch.stack([adjustment([(role, r[i])], codes) for r in rows])

    k = channel("knowledge", 2)
    a = channel("activity", 3)
    return x, y, k, a, (k + 2 * a) / 3


def metrics(s, y, h, c):
    rank = ranks(s, y).double()
    hit = (rank <= 5).double()
    ids = top(s)
    return torch.stack(
        [
            hit / 5,
            hit,
            hit / (rank + 1).log2(),
            1 / rank,
            h.gather(1, ids).mean(1),
            c.gather(1, ids).mean(1),
        ],
        1,
    )


def write(name, data):
    with (DOC / name).open("x") as f:
        f.write(json.dumps(data, indent=2) + "\n")


@torch.no_grad()
def main():
    m, d = load()
    dev, final = draw(development()[0])
    private_write(WORK / "reserved.json", json.dumps(final).encode())
    x, y, k, a, c = inputs(dev, d["codes"])
    out = {}
    for name, q in [("full", x), ("short", x[:, :1])]:
        s = m(q)
        h = m.evidence(q)[:, :, 0]
        out[name] = {v: metrics(s + v * c, y, h, c).mean(0).tolist() for v in [0, 4, 8]}
    valid = [v for v in [4, 8] if out["full"][v][4] >= out["full"][0][4] - 0.05]
    chosen = max(valid, key=lambda v: sum(z[v][5] for z in out.values()), default=0)
    write(
        "lock.json",
        dict(
            protocol=sha(DOC / "protocol.md"),
            graph=sha(DOC / "graph.json"),
            reserved=sha(WORK / "reserved.json"),
            dev=len(dev),
            final=len(final),
            metrics=out,
            selected=chosen,
        ),
    )
    print(len(dev), len(final), chosen)


if __name__ == "__main__":
    main()
