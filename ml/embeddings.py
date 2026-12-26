"""Word2Vec, then TransE. Gives the ranker its occupation, concept and relation vectors."""

import re

import torch
from torch.nn import functional as F

from ml.data import RELATIONS


def require(condition):
    if not condition:
        raise ValueError("Invalid concept representation")


def skipgram_loss(w, context, batch, negatives):
    vec = w[batch[:, 0]]
    return (
        F.softplus(-(vec * context[batch[:, 1]]).sum(1))
        + F.softplus((vec[:, None] * context[negatives]).sum(-1)).sum(1)
    ).mean()


def word2vec(docs):
    torch.manual_seed(908)
    tokens = [re.findall(r"[^\W_]+", s.casefold()) for s in docs]
    vocab = sorted(set(w for row in tokens for w in row))
    idx = {w: i for i, w in enumerate(vocab)}
    rows = [torch.tensor([idx[w] for w in row]) for row in tokens]
    require(all(len(row) > 0 for row in rows))
    unigram = torch.bincount(torch.cat(rows)).float().pow(0.75)
    pairs = torch.tensor(
        [
            (row[i], row[j])
            for ids in rows
            for row in [ids.tolist()]
            for i in range(len(row))
            for j in range(max(0, i - 2), min(len(row), i + 3))
            if i != j
        ]
    )
    w = torch.nn.Parameter(torch.empty(len(vocab), 32).uniform_(-1 / 64, 1 / 64))
    context = torch.nn.Parameter(torch.zeros_like(w))
    opt = torch.optim.Adam([w, context], lr=0.01)
    curve = []
    for _ in range(5):
        cost = 0
        for b in pairs[torch.randperm(len(pairs))].split(2048):
            neg = torch.multinomial(unigram, len(b) * 5, replacement=True).reshape(-1, 5)
            loss = skipgram_loss(w, context, b, neg)
            require(loss.isfinite())
            opt.zero_grad()
            loss.backward()
            opt.step()
            cost += loss.item() * len(b)
        curve.append(cost / len(pairs))
    vectors = F.normalize(torch.stack([w.detach()[r].mean(0) for r in rows]))
    require((vectors.norm(dim=1) > 0.99).all())
    return vectors, dict(
        vocabulary=len(vocab), tokens=sum(map(len, rows)), pairs=len(pairs), curve=curve
    )


def distance(entities, relations, batch):
    i, r, j = batch.T
    return (entities[i] + relations[r] - entities[j]).abs().sum(-1)


def noise(edges, mask):
    """Swap each occupation for one that lacks the concept. These are the false examples."""
    out = edges.clone()
    pending = torch.arange(len(edges))
    for _ in range(5000):
        out[pending, 0] = torch.randint(len(mask), (len(pending),))
        pending = pending[mask[out[pending, 0], out[pending, 2]]]
        if not len(pending):
            return out
    raise ValueError("Unable to sample an unobserved job")


def embed(panel):
    """Skip-gram over graph labels, then translation over every typed observation."""
    jobs = len(panel.codes)
    names = [n["name"] for n in panel.nodes]
    docs = [[] for _ in range(jobs)]
    for j, i in panel.edges:
        docs[j].append(names[i])
    initial, stats = word2vec([" ".join(row) for row in docs] + names)
    torch.manual_seed(909)
    entity = initial.clone().requires_grad_()
    relation = (torch.randn(len(RELATIONS), 32) * 0.1).requires_grad_()
    edges = panel.triples + torch.tensor([0, 0, jobs])
    known = torch.zeros(jobs, jobs + len(names), dtype=torch.bool)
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
    state = dict(initial=initial, entity=entity.detach(), relation=relation.detach())
    return state, dict(skipgram=stats, transe=curve)
