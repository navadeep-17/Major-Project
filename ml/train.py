"""Joint training of the GCN, GMF and evidence ranker, with matched controls.

Never scores the occupations reserved for the final evaluation.
"""

import argparse
import json
import random
import sys
from concurrent.futures import ThreadPoolExecutor
from subprocess import run

import torch
from safetensors.torch import load as unpack
from safetensors.torch import load_file, save
from torch.nn import functional as F

from ml.data import (
    CONTEXT,
    LENGTH,
    LOCK,
    MODEL,
    ORIGIN,
    RECORDS,
    Sampler,
    digest,
    load,
    pad,
    partition,
    private_write,
    probes,
)
from ml.embeddings import embed
from ml.model import Ranker, means, restore

SEEDS = (42, 43, 44)
ARMS = ("joint", "gcn", "gmf", "evidence", "free", "randomized", "untranslated", "origin")
EPOCHS = 40


def assemble(panel, state, arm, seed):
    """Controls change only what the graph contributes. Direct evidence stays true."""
    jobs = len(panel.codes)
    entity = state["initial" if arm == "untranslated" else "entity"]
    typed, present = means(entity, panel.triples, jobs)
    generator = torch.Generator().manual_seed(seed + 100)
    if arm == "randomized":
        order = torch.randperm(jobs, generator=generator)
        entity = torch.cat([entity[order], entity[jobs:]])
        typed, present = typed[order], present[order]
    if arm == "free":
        size = typed.norm(dim=-1).mean()
        typed = F.normalize(torch.randn(typed.shape, generator=generator), dim=-1) * size
        roots = F.normalize(torch.randn(jobs, entity.size(1), generator=generator), dim=1)
        entity = torch.cat([roots, entity[jobs:]])
        present = torch.ones_like(present)
    links = panel.triples[:, [0, 2]].T.contiguous()
    kind = arm if arm in ("gcn", "gmf", "evidence") else "joint"
    return Ranker(
        entity, state["relation"], typed, present, links, panel.strength, panel.kind, kind
    )


def ndcg(scores, grades, k=8):
    """Graded gain at the number of careers the application shows."""
    discount = 1 / torch.log2(torch.arange(k) + 2.0)
    top = scores.argsort(dim=1, descending=True, stable=True)[:, :k]
    ideal = (grades.sort(dim=1, descending=True).values[:, :k] * discount).sum(1)
    return (grades.gather(1, top) * discount).sum(1) / ideal.clamp_min(1e-9)


def without(scores, origins):
    """Finding the source occupation again must never earn credit."""
    return scores.scatter(1, origins[:, None], -torch.inf)


@torch.no_grad()
def predict(model, x, c):
    return torch.cat([model(a, b) for a, b in zip(x.split(64), c.split(64), strict=True)])


def fit(panel, state, arm, seed):
    parts = partition(len(panel.codes))
    train = parts["train"]
    columns = torch.tensor(train)
    where = {j: k for k, j in enumerate(train)}
    held = probes(panel, parts["development"], 777)
    sampler = Sampler(panel, seed)
    rng = random.Random(seed)
    torch.manual_seed(seed)
    model = assemble(panel, state, arm, seed)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.003, weight_decay=1e-3)
    best = -1
    curve = []
    for epoch in range(1, EPOCHS + 1):
        model.train()
        order = train * 3
        rng.shuffle(order)
        cost = 0
        for start in range(0, len(order), 64):
            origins = order[start : start + 64]
            rows = [sampler.training(j) for j in origins]
            own = torch.tensor([where[j] for j in origins])
            # Development and test occupations have no column here, positive or negative.
            target = panel.grades[origins][:, columns]
            if arm == "origin":
                target = torch.zeros_like(target)
            target[torch.arange(len(own)), own] = ORIGIN
            target = target / target.sum(1, keepdim=True)
            scores = model(pad([r[0] for r in rows], LENGTH), pad([r[1] for r in rows], CONTEXT))
            loss = -(target * scores[:, columns].log_softmax(1)).sum(1).mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            cost += loss.item() * len(origins)
        if epoch % 2:
            continue
        model.eval()
        quality = [
            ndcg(without(predict(model, x, c), y), panel.grades[y]).mean().item()
            for x, c, y in held.values()
        ]
        mean = sum(quality) / len(quality)
        curve.append([epoch, cost / len(order), mean])
        if mean > best:
            best = mean
            chosen = dict(epoch=epoch, development=dict(zip(held, quality, strict=True)))
            blob = save({k: v.contiguous() for k, v in model.state_dict().items()})
    file = f"{arm}-{seed}.safetensors"
    private_write(MODEL / file, blob)
    replay = restore(unpack(blob), model.arm)
    x, c, _ = held["five_context"]
    model.load_state_dict(unpack(blob))
    assert torch.equal(predict(replay, x[:32], c[:32]), predict(model.eval(), x[:32], c[:32]))
    return dict(
        arm=arm, seed=seed, file=file, sha256=digest(blob), mean=best, curve=curve, **chosen
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", nargs=2, metavar=("ARM", "SEED"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    torch.set_num_threads(1)
    panel = load()
    if args.fit:
        state = load_file(MODEL / "graph.safetensors")
        record = fit(panel, state, args.fit[0], int(args.fit[1]))
        private_write(MODEL / f"{args.fit[0]}-{args.fit[1]}.json", json.dumps(record).encode())
        return
    if (RECORDS / "results.json").exists() and not LOCK.exists():
        raise SystemExit("Results exist without a lock.")
    MODEL.mkdir(mode=0o700, parents=True, exist_ok=False)
    state, stats = embed(panel)
    private_write(MODEL / "graph.safetensors", save(state))
    jobs = [(arm, seed) for seed in SEEDS for arm in ARMS]

    def child(job):
        command = [sys.executable, "-m", "ml.train", "--fit", job[0], str(job[1])]
        run(command, check=True)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(child, jobs))
    runs = [json.loads((MODEL / f"{a}-{s}.json").read_bytes()) for a, s in jobs]
    chosen = max((r for r in runs if r["arm"] == "joint"), key=lambda r: r["mean"])
    mapping = json.dumps(
        dict(generation=panel.generation, codes=panel.codes, nodes=panel.nodes)
    ).encode()
    private_write(MODEL / "mapping.json", mapping)
    private_write(MODEL / "model.safetensors", (MODEL / chosen["file"]).read_bytes())
    record = dict(
        protocol=digest((RECORDS / "protocol.md").read_bytes()),
        plan=digest((RECORDS / "final.md").read_bytes()),
        generation=panel.generation,
        mapping=digest(mapping),
        graph=digest((MODEL / "graph.safetensors").read_bytes()),
        checkpoint=chosen["sha256"],
        selected=chosen["file"],
        edges=len(panel.edges),
        concepts=len(panel.nodes),
        embedding=stats,
        runs=runs,
    )
    text = json.dumps(record, indent=1) + "\n"
    if LOCK.exists() and LOCK.read_text(encoding="utf-8") != text:
        raise SystemExit("Replay differs from the committed lock. Do not serve it.")
    LOCK.write_text(text, encoding="utf-8", newline="\n")
    for arm in ARMS:
        print(arm, *(round(r["mean"], 4) for r in runs if r["arm"] == arm))


if __name__ == "__main__":
    main()
