"""Fit role-aware rankers and matched controls. Never scores a reserved occupation."""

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

from ml.representations import digest, distance, private_write, word2vec
from ml.sk10.train import ndcg, without
from ml.sk11.data import (
    DOC,
    HAVE,
    KNOW,
    LABEL_KINDS,
    RELATIONS,
    WANT,
    WORK,
    Sampler,
    load,
    pad,
    partition,
    probes,
)
from ml.sk11.model import Ranker, restore
from ml.skills.model import noise

SEEDS = (42, 43, 44)
ARMS = (
    "joint",
    "gcn",
    "gmf",
    "evidence",
    "free",  # Random occupation vectors in place of the graph.
    "randomized",  # Real neighbourhoods given to the wrong occupations.
    "roleless",  # Same network and labels, but one bag of context as in CC-SK10.
    "related",  # Same network, only the label table CC-SK10 used.
    "one_hop",
    "untranslated",  # Word2Vec without TransE.
    "ordered",  # The CC-SK10 skip-gram corpus.
    "strict",  # Reserved and development occupations leave representation fitting too.
)
EPOCHS = 60
ORIGIN = 12.0
MIX = (0.5, 0.25, 0.25)
SHARE = 0.5  # Weight of each branch ranking alone.
LEAN = 0.0  # Penalty on favouring long attribute lists, tried after the rejection.


def embed(panel, jobs=None, ordered=False):
    """Skip-gram over concept labels, then translation over every typed observation.

    A document lists one occupation's concepts. Their order means nothing, so each document is
    read in three random orders and a word meets different neighbours each time.
    """
    jobs = list(range(len(panel.codes))) if jobs is None else jobs
    place = {j: k for k, j in enumerate(jobs)}
    edges = [(place[j], r, i) for (j, i), (r, _) in panel.edges.items() if j in place]
    seen = sorted({i for _, _, i in edges})
    where = {i: k for k, i in enumerate(seen)}
    names = [panel.nodes[i]["name"] for i in seen]
    docs = [[] for _ in jobs]
    for j, _, i in edges:
        docs[j].append(names[where[i]])
    rng = random.Random(907)
    again = []
    for _ in range(0 if ordered else 2):
        again += [" ".join(rng.sample(row, len(row))) for row in docs]
    first = docs if ordered else [rng.sample(row, len(row)) for row in docs]
    rows = [" ".join(row) for row in first] + names
    initial, stats = word2vec(rows + again)
    initial = initial[: len(rows)]
    torch.manual_seed(909)
    entity = initial.clone().requires_grad_()
    relation = (torch.randn(len(RELATIONS), 32) * 0.1).requires_grad_()
    edges = torch.tensor([[j, r, len(jobs) + where[i]] for j, r, i in edges])
    known = torch.zeros(len(jobs), len(rows), dtype=torch.bool)
    known[edges[:, 0], edges[:, 2]] = True
    # A concept observed everywhere has no valid corruption and teaches no contrast.
    edges = edges[~known.all(0)[edges[:, 2]]]
    optimizer = torch.optim.Adam([entity, relation], lr=0.005)
    curve = []
    for _ in range(12):
        corrupted = noise(edges, known)
        cost = 0
        for b in torch.randperm(len(edges)).split(1024):
            gap = distance(entity, relation, edges[b]) - distance(entity, relation, corrupted[b])
            loss = F.relu(1 + gap).mean()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            with torch.no_grad():
                entity.copy_(F.normalize(entity))
            cost += loss.item() * len(b)
        curve.append(cost / len(edges))

    def spread(x):
        """Concept rows in panel order. A concept nobody visible lists stays at zero."""
        return torch.zeros(len(panel.nodes), 32).index_copy_(0, torch.tensor(seen), x[len(jobs) :])

    state = dict(
        initial=spread(initial), concept=spread(entity.detach()), relation=relation.detach()
    )
    return {k: v.contiguous() for k, v in state.items()}, dict(skipgram=stats, transe=curve)


def assemble(panel, state, arm, seed, visible=None):
    """Controls change only what the network reads. Direct evidence stays true."""
    jobs = len(panel.codes)
    generator = torch.Generator().manual_seed(seed + 100)
    triples, strength = panel.triples, panel.strength
    if visible is not None:
        known = state["concept"].norm(dim=1)[triples[:, 2]] > 0
        triples, strength = triples[known], strength[known]
        fitted = torch.isin(triples[:, 0], torch.tensor(visible))
        counted, total = triples[fitted], len(visible)
    else:
        counted, total = triples, jobs
    degree = torch.bincount(counted[:, 2], minlength=len(panel.nodes))
    size = torch.bincount(counted[:, 0], minlength=jobs).float()
    moved = torch.randperm(jobs, generator=generator) if arm == "randomized" else None
    vague = F.normalize(torch.randn(jobs, len(RELATIONS), 32, generator=generator), dim=-1)
    return Ranker(
        dict(
            concept=state["initial" if arm == "untranslated" else "concept"],
            relation=state["relation"],
            idf=1 + torch.log((total + 1) / (degree + 1)),
            kind=panel.kind,
            size=size[size > 0].median(),
            triples=triples.contiguous(),
            strength=strength.contiguous(),
            moved=torch.arange(jobs) if moved is None else moved,
            vague=vague if arm == "free" else torch.zeros(1),
        ),
        jobs,
        arm,
    )


@torch.no_grad()
def predict(model, student, chosen=None):
    parts = zip(*(x.split(64) for x in student), strict=True)
    return torch.cat([model(*p, chosen=chosen) for p in parts])


def batch(rows):
    return tuple(pad([r[k] for r in rows], w) for k, w in enumerate((HAVE, KNOW, WANT)))


def fit(panel, state, arm, seed):
    parts = partition(len(panel.codes))
    train = parts["train"]
    columns = torch.tensor(train)
    where = {j: k for k, j in enumerate(train)}
    held = probes(panel, parts["development"], 777)
    # Reserved and development occupations have no column here, positive or negative.
    labels = {k: v[:, columns] for k, v in panel.grades.items()}
    sampler = Sampler(panel, seed)
    rng = random.Random(seed)
    torch.manual_seed(seed)
    model = assemble(panel, state, arm, seed, train if arm == "strict" else None)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0015, weight_decay=1e-3)
    best, curve = -1, []
    for epoch in range(1, EPOCHS + 1):
        model.train()
        order = train * 3
        rng.shuffle(order)
        cost = 0
        for start in range(0, len(order), 64):
            rows, target = [], []
            for j in order[start : start + 64]:
                label = "related" if arm == "related" else rng.choices(LABEL_KINDS, MIX)[0]
                if not labels[label][j].any():
                    label = "related"
                rows.append(sampler.training(j, label))
                row = labels[label][j].clone()
                row[where[j]] = ORIGIN
                target.append(row / row.sum())
            target = torch.stack(target)

            def listwise(scores, target=target):
                return -(target * scores.log_softmax(1)).sum(1).mean()

            trace = {}
            loss = listwise(model(*batch(rows), chosen=columns, trace=trace))
            if model.arm == "joint":
                direct = trace["features"] @ trace["weights"]
                loss = loss + SHARE * sum(listwise(trace[b] + direct) for b in ("gcn", "gmf"))
            if LEAN:
                usual = trace["gcn"].mean(0) + trace["gmf"].mean(0)
                links = trace["graph"].observed.sum(0).log()
                pair = torch.stack([usual, links])
                loss = loss + LEAN * torch.corrcoef(pair)[0, 1].square()
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            cost += loss.item() * len(rows)
        if epoch % 3:
            continue
        model.eval()
        quality = {
            name: ndcg(without(predict(model, q), y), panel.grades[label][y]).mean().item()
            for name, (q, y, label) in held.items()
        }
        mean = sum(quality.values()) / len(quality)
        curve.append([epoch, cost / len(order), mean])
        if mean > best:
            best, chosen = mean, dict(epoch=epoch, development=quality)
            blob = save({k: v.contiguous() for k, v in model.state_dict().items()})
    file = f"{arm}-{seed}.safetensors"
    private_write(WORK / file, blob)
    model.load_state_dict(unpack(blob))
    student = tuple(x[:32] for x in held["five_context"][0])
    assert torch.equal(predict(restore(unpack(blob), arm), student), predict(model.eval(), student))
    return dict(
        arm=arm, seed=seed, file=file, sha256=digest(blob), mean=best, curve=curve, **chosen
    )


def states(panel):
    train = partition(len(panel.codes))["train"]
    options = dict(graph={}, ordered=dict(ordered=True), strict=dict(jobs=train))
    stats = {}
    for name, option in options.items():
        state, stats[name] = embed(panel, **option)
        private_write(WORK / f"{name}.safetensors", save(state))
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fit", nargs=2, metavar=("ARM", "SEED"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    torch.set_num_threads(1)
    panel = load()
    if args.fit:
        arm, seed = args.fit[0], int(args.fit[1])
        state = load_file(WORK / f"{arm if arm in ('ordered', 'strict') else 'graph'}.safetensors")
        record = fit(panel, state, arm, seed)
        private_write(WORK / f"{arm}-{seed}.json", json.dumps(record).encode())
        return
    stats = states(panel)
    jobs = [(arm, seed) for seed in SEEDS for arm in ARMS]

    def child(job):
        run([sys.executable, "-m", "ml.sk11.train", "--fit", job[0], str(job[1])], check=True)

    with ThreadPoolExecutor(6) as pool:
        list(pool.map(child, jobs))
    runs = [json.loads((WORK / f"{a}-{s}.json").read_bytes()) for a, s in jobs]
    chosen = max((r for r in runs if r["arm"] == "joint"), key=lambda r: r["mean"])
    mapping = json.dumps(
        dict(generation=panel.generation, codes=panel.codes, nodes=panel.nodes)
    ).encode()
    private_write(WORK / "mapping.json", mapping)
    private_write(WORK / "model.safetensors", (WORK / chosen["file"]).read_bytes())
    record = dict(
        protocol=digest((DOC / "protocol.md").read_bytes()),
        generation=panel.generation,
        labels={p.name: digest(p.read_bytes()) for p in sorted((WORK / "labels").iterdir())},
        mapping=digest(mapping),
        graph=digest((WORK / "graph.safetensors").read_bytes()),
        checkpoint=chosen["sha256"],
        selected=chosen["file"],
        edges=len(panel.edges),
        concepts=len(panel.nodes),
        embedding=stats,
        runs=runs,
    )
    path = DOC / "lock.json"
    text = json.dumps(record, indent=1) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") != text:
        raise SystemExit("Replay differs from the committed CC-SK11 lock.")
    path.write_text(text, encoding="utf-8", newline="\n")
    for arm in ARMS:
        print(arm, *(round(r["mean"], 4) for r in runs if r["arm"] == arm))


if __name__ == "__main__":
    main()
