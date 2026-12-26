"""The served ranker, CC-SK10: one jointly trained GCN, GMF and evidence model.

Occupation vectors are functions of the graph. No parameter belongs to a single occupation,
so an occupation without any relevance label is scored exactly like a labelled one.
"""

import torch
from torch import nn
from torch.nn import functional as F

WIDTH = 32
FEATURES = ("skills", "importance", "knowledge", "direction")


def unit(x):
    mean = x.mean(1, keepdim=True)
    return mean, (x - mean).square().mean(1, keepdim=True).sqrt().clamp_min(1e-6)


def means(entity, triples, jobs, relations=8):
    """Typed concept means, each paired with the mean of the occupations behind them."""
    j, r, i = triples.T

    def mean(x, index, size):
        total = torch.zeros(size, x.size(1)).index_add_(0, index, x)
        return total / torch.bincount(index, minlength=size).clamp_min(1)[:, None]

    root, concept = entity[:jobs], entity[jobs:]
    back = mean(root[j], i, len(concept))
    slot = j * relations + r
    typed = mean(torch.cat([concept[i], back[i]], 1), slot, jobs * relations)
    present = torch.bincount(slot, minlength=jobs * relations) > 0
    return typed.view(jobs, relations, -1), present.view(jobs, relations).float()


class Ranker(nn.Module):
    def __init__(self, entity, relation, typed, present, links, strength, kind, arm="joint"):
        super().__init__()
        self.arm = arm
        self.jobs = len(typed)
        for name, value in dict(
            entity=entity, typed=typed, present=present, links=links, strength=strength, kind=kind
        ).items():
            self.register_buffer(name, value)
        j, i = links
        observed = torch.zeros(len(kind), self.jobs)
        observed[i, j] = 1
        weight = torch.zeros_like(observed)
        weight[i, j] = strength
        self.register_buffer("observed", observed, persistent=False)
        self.register_buffer("weight", weight, persistent=False)
        self.register_buffer(
            "idf", 1 + torch.log((self.jobs + 1) / (observed.sum(1) + 1)), persistent=False
        )
        # Occupations with long attribute lists collect matches by chance.
        size = observed.sum(0)
        self.register_buffer(
            "discount", (size.median() / size.clamp_min(1)).sqrt().clamp_max(1), persistent=False
        )
        relations = typed.size(1)
        # Shared student encoder.
        self.attend = nn.Linear(WIDTH, 1, bias=False)
        self.skill = nn.Linear(WIDTH, WIDTH)
        self.context = nn.Linear(WIDTH, WIDTH, bias=False)
        # Graph branch.
        self.relation = nn.Parameter(relation.clone())
        self.root = nn.Linear(WIDTH, WIDTH, bias=False)
        self.message = nn.Linear(2 * WIDTH, WIDTH)
        # Factor branch. Factors are generated from the same typed neighbourhood.
        self.factor = nn.Linear(relations * 2 * WIDTH, WIDTH, bias=False)
        # Joint readout and calibrated direct evidence.
        self.head_gcn = nn.Parameter(torch.ones(WIDTH))
        self.head_gmf = nn.Parameter(torch.ones(WIDTH))
        self.scale = nn.Parameter(torch.tensor(1.0))
        self.evidence = nn.Parameter(torch.ones(len(FEATURES)))
        self.drop = nn.Dropout(0.2)

    def student(self, x, c):
        concept = self.entity[self.jobs :]
        ids = x.clamp_min(0)
        e = concept[ids]
        # Rare concepts start with more attention. The learned term can override that prior.
        pool = self.attend(e).squeeze(-1) + self.idf[ids].log()
        pool = pool.masked_fill(x < 0, -torch.inf).softmax(1)
        seen = (c >= 0).float()
        extra = (concept[c.clamp_min(0)] * seen[..., None]).sum(1)
        extra = extra / seen.sum(1, keepdim=True).clamp_min(1)
        return torch.tanh(self.skill((e * pool[..., None]).sum(1)) + self.context(extra)), pool

    def occupations(self):
        root = self.root(self.entity[: self.jobs])
        message = torch.tanh(self.message(self.typed)) * self.present[..., None]
        factor = F.normalize(self.factor(self.drop(self.typed).flatten(1)), dim=1) * 2**0.5
        return root, message, factor

    def features(self, x, c):
        def share(ids, table):
            valid = ids >= 0
            at = ids.clamp_min(0)
            w = self.idf[at] * valid
            return torch.einsum("bl,blj->bj", w, table[at]) / w.sum(1, keepdim=True).clamp_min(1e-6)

        count = (x >= 0).sum(1, keepdim=True)
        general = (self.kind == 0)[:, None]
        study = torch.where(self.kind[c.clamp_min(0)] == 2, c, -1)
        direction = torch.where(self.kind[c.clamp_min(0)] == 3, c, -1)
        found = torch.stack(
            [
                # Shrink overlap on short profiles, where one lucky match means little.
                share(x, self.observed) * count / (count + 2),
                share(x, self.weight * general),
                share(study, self.weight),
                share(direction, self.observed),
            ],
            -1,
        )
        return found * self.discount[:, None]

    def forward(self, x, c, trace=None):
        p, pool = self.student(x, c)
        root, message, factor = self.occupations()
        p = self.drop(p)
        logits = (p @ self.relation.T)[:, None].expand(-1, self.jobs, -1)
        attention = logits.masked_fill(self.present[None] == 0, -torch.inf).softmax(-1)
        g = p * self.head_gcn
        gcn = g @ root.T + torch.einsum("bjr,jrd,bd->bj", attention, message, g)
        gmf = (p * self.head_gmf) @ factor.T
        raw = gcn if self.arm == "gcn" else gmf if self.arm == "gmf" else gcn + gmf
        mean, std = unit(raw)
        scale = F.softplus(self.scale)
        neural = scale * (raw - mean) / std
        if self.arm == "evidence":
            neural = 0 * neural
        f = self.features(x, c)
        weights = F.softplus(self.evidence) * 2
        score = neural + f @ weights
        if trace is not None:
            trace.update(
                pool=pool,
                student=p,
                attention=attention,
                root=root,
                message=message,
                factor=factor,
                gcn=gcn,
                gmf=gmf,
                raw=raw,
                mean=mean,
                std=std,
                scale=scale,
                neural=neural,
                features=f,
                weights=weights,
            )
        return score


BUFFERS = ("entity", "relation", "typed", "present", "links", "strength", "kind")


def restore(state, arm="joint"):
    model = Ranker(*(state[k] for k in BUFFERS), arm=arm)
    model.load_state_dict(state)
    return model.eval()
