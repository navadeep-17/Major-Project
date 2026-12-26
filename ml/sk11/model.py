"""CC-SK11. What a student has and what they want stay apart from input to score.

Every occupation vector is computed from the graph. No parameter belongs to one occupation and
no score is standardised over the candidates. The second hop does read other occupations, so
scores refer to one fixed graph.
"""

import torch
from torch import nn
from torch.nn import functional as F

WIDTH = 32
ROLES = ("have", "want")
FEATURES = ("skills", "importance", "studied", "wanted_activity", "wanted_skill")
# Relations a role's global factor reads. Knowledge can be held or wanted.
READS = ((2, 3, 5, 6), (0, 1, 2, 3, 4, 5, 6, 7))
LEVEL = False  # Fixed student length, tried after the rejection and not adopted.
BUFFERS = ("concept", "relation", "idf", "kind", "size", "triples", "strength", "moved", "vague")


def sparse(row, column, value, shape):
    return torch.sparse_coo_tensor(torch.stack([row, column]), value, shape).coalesce()


class Graph:
    """Sparse tables for one set of occupations. Training builds them for labelled ones only.

    `moved` is the randomized control: an occupation borrows another one's neighbours inside
    the network, while direct evidence stays true.
    """

    def __init__(self, triples, strength, concepts, relations, jobs, chosen=None, moved=None):
        self.chosen = torch.arange(jobs) if chosen is None else chosen
        self.jobs = len(self.chosen)
        place = torch.full((jobs,), -1)
        place[self.chosen] = torch.arange(self.jobs)

        def pick(at):
            keep = place[at] >= 0
            return place[at[keep]], triples[keep, 1], triples[keep, 2], strength[keep]

        j, _, i, value = pick(triples[:, 0])
        self.observed = torch.zeros(concepts, self.jobs)
        self.observed[i, j] = 1
        self.weight = torch.zeros(concepts, self.jobs)
        self.weight[i, j] = value
        j, r, i, value = pick(triples[:, 0] if moved is None else moved[triples[:, 0]])
        # A concept seen under two relations is two neighbours: one vector, two relations.
        pair, slot = torch.unique(i * relations + r, return_inverse=True)
        self.concept, self.relation = pair // relations, pair % relations
        self.to_job = sparse(j, slot, value, (self.jobs, len(pair)))
        mass = torch.zeros(len(pair)).index_add_(0, slot, value)
        self.to_concept = sparse(slot, j, value / mass[slot], (len(pair), self.jobs))
        at = j * relations + r
        total = torch.zeros(self.jobs * relations).index_add_(0, at, value)
        self.typed = sparse(at, slot, value / total[at], (self.jobs * relations, len(pair)))


class Ranker(nn.Module):
    def __init__(self, tables, jobs, arm="joint"):
        super().__init__()
        self.jobs, self.arm = jobs, arm if arm in ("gcn", "gmf", "evidence") else "joint"
        self.roles = arm != "roleless"
        self.hops = 1 if arm == "one_hop" else 2
        self.level = LEVEL
        for name in BUFFERS:
            self.register_buffer(name, tables[name])
        relations = len(self.relation)
        # Concept vectors start from TransE and may move a little under supervision.
        self.shift = nn.Parameter(torch.zeros_like(self.concept))
        # Shared student encoder: one attention, one map per kind of statement.
        self.attend = nn.Linear(WIDTH, 1, bias=False)
        self.held = nn.Linear(WIDTH, WIDTH)
        self.studied = nn.Linear(WIDTH, WIDTH, bias=False)
        self.wanted = nn.Linear(WIDTH, WIDTH)
        # GCN: occupations inform concepts, then the student reads each occupation's concepts.
        self.spread = nn.Linear(WIDTH, WIDTH, bias=False)
        self.key = nn.Linear(WIDTH, WIDTH, bias=False)
        self.relation_key = nn.Parameter(self.relation.clone())
        self.sharpness = nn.Parameter(torch.tensor(4.0))
        self.message = nn.Linear(WIDTH, WIDTH)
        self.root = nn.Linear(WIDTH, WIDTH, bias=False)
        # GMF: one global occupation factor per role, the same for every student.
        self.factor = nn.ModuleList(nn.Linear(relations * WIDTH, WIDTH, bias=False) for _ in ROLES)
        reads = torch.zeros(len(ROLES), relations)
        for row, chosen in zip(reads, READS, strict=True):
            row[list(chosen)] = 1
        self.register_buffer("reads", reads, persistent=False)
        self.head_gcn = nn.Parameter(torch.ones(len(ROLES), WIDTH) / WIDTH**0.5)
        self.head_gmf = nn.Parameter(torch.ones(len(ROLES), WIDTH) / WIDTH**0.5)
        self.scale = nn.Parameter(torch.ones(2))
        self.evidence = nn.Parameter(torch.ones(len(FEATURES)))
        self.drop = nn.Dropout(0.2)
        self._graphs = {}

    def graph(self, chosen=None):
        """One table set per candidate list. Training reuses its own on every step."""
        key = None if chosen is None else tuple(chosen.tolist())
        if key not in self._graphs:
            shape = len(self.kind), len(self.relation), self.jobs
            moved = None if torch.equal(self.moved, torch.arange(self.jobs)) else self.moved
            self._graphs[key] = Graph(self.triples, self.strength, *shape, chosen, moved)
        return self._graphs[key]

    def pool(self, concept, ids, rarity):
        """Attention over stated terms. Rare ones start higher and training can override it."""
        at = ids.clamp_min(0)
        logit = self.attend(concept[at]).squeeze(-1) + rarity * self.idf[at].log()
        weight = logit.masked_fill(ids < 0, -1e9).softmax(1) * (ids >= 0)
        return (concept[at] * weight[..., None]).sum(1), weight

    def student(self, concept, held, studied, wanted):
        h, a = self.pool(concept, held, 1)
        k, b = self.pool(concept, studied, 0)
        w, c = self.pool(concept, wanted, 1)
        if self.roles:
            have = torch.tanh(self.held(h) + self.studied(k))
            want = torch.tanh(self.wanted(w)) * (wanted >= 0).any(1, keepdim=True)
        else:
            k, b = self.pool(concept, torch.cat([studied, wanted], 1), 0)
            have = torch.tanh(self.held(h) + self.studied(k))
            want = 0 * have
        both = torch.stack([have, want])
        if self.level:
            # One length for every profile, so a short one does not silence the network.
            both = both * (WIDTH**0.5 / 2) / both.square().sum((0, 2), keepdim=True).sqrt()
        return both, (a, b, c)

    def occupations(self, g, concept):
        # TransE says occupation + relation = concept, so an occupation is concept - relation.
        base = concept[g.concept] - self.relation[g.relation]
        root = F.normalize(torch.sparse.mm(g.to_job, base), dim=1)
        node = concept[g.concept]
        if self.hops == 2:
            back = torch.sparse.mm(g.to_concept, root)
            node = F.normalize(node + torch.tanh(self.spread(back)), dim=1)
        typed = torch.sparse.mm(g.typed, self.drop(node)).view(g.jobs, -1, WIDTH)
        if self.vague.dim() == 3:  # Graph-free control.
            typed = self.vague[g.chosen]
            root = F.normalize(typed.sum(1), dim=1)
        factor = torch.stack(
            [
                F.normalize(f((typed * m[None, :, None]).flatten(1)), dim=1) * 2**0.5
                for f, m in zip(self.factor, self.reads, strict=True)
            ]
        )
        return root, node, factor

    def attention(self, g, node, p):
        """Weight of every neighbour before it is shared out within each occupation."""
        key = F.normalize(self.key(node) + self.relation_key[g.relation], dim=1)
        logit = F.softplus(self.sharpness) * F.normalize(p, dim=1) @ key.T
        weight = (logit - logit.amax(1, keepdim=True)).exp()
        return weight, torch.sparse.mm(g.to_job, weight.T).T.clamp_min(1e-12)

    def features(self, g, held, studied, wanted):
        def share(ids, table, valid):
            at = ids.clamp_min(0)
            w = self.idf[at] * valid
            return torch.einsum("bl,blj->bj", w, table[at]) / w.sum(1, keepdim=True).clamp_min(1e-6)

        count = (held >= 0).sum(1, keepdim=True)
        general = (self.kind == 0)[:, None]
        kind = self.kind[wanted.clamp_min(0)]
        found = torch.stack(
            [
                # Shrink overlap on short profiles, where one lucky match means little.
                share(held, g.observed, held >= 0) * count / (count + 2),
                share(held, g.weight * general, held >= 0),
                share(studied, g.weight, studied >= 0),
                share(wanted, g.observed, (wanted >= 0) & (kind == 3)),
                share(wanted, g.weight, (wanted >= 0) & (kind != 3)),
            ],
            -1,
        )
        # Occupations with long attribute lists collect matches by chance.
        links = g.observed.sum(0).clamp_min(1)
        return found * (self.size / links).sqrt().clamp_max(1)[:, None]

    def forward(self, held, studied, wanted, chosen=None, trace=None):
        g = self.graph(chosen)
        concept = self.concept + self.shift
        p, pools = self.student(concept, held, studied, wanted)
        root, node, factor = self.occupations(g, concept)
        p = self.drop(p)
        message = torch.tanh(self.message(node))
        gcn, gmf, weights = [], [], []
        for s in range(len(ROLES)):
            q = p[s] * self.head_gcn[s]
            w, total = self.attention(g, node, p[s])
            passed = torch.sparse.mm(g.to_job, (w * (q @ message.T)).T).T / total
            passed = 0 * passed if self.vague.dim() == 3 else passed
            gcn.append(q @ self.root(root).T + passed)
            gmf.append((p[s] * self.head_gmf[s]) @ factor[s].T)
            weights.append((w, total))
        scale = F.softplus(self.scale) * 4
        gcn, gmf = scale[0] * torch.stack(gcn), scale[1] * torch.stack(gmf)
        parts = dict(gcn=gcn.sum(0), gmf=gmf.sum(0))
        neural = {**parts, "evidence": 0 * parts["gcn"]}.get(self.arm, parts["gcn"] + parts["gmf"])
        f = self.features(g, held, studied, wanted)
        evidence = F.softplus(self.evidence) * 2
        score = neural + f @ evidence
        if trace is not None:
            trace.update(
                graph=g,
                student=p,
                pools=pools,
                root=root,
                node=node,
                message=message,
                factor=factor,
                attention=weights,
                gcn_by_role=gcn,
                gmf_by_role=gmf,
                scale=scale,
                features=f,
                weights=evidence,
                **parts,
            )
        return score


def restore(state, arm="joint"):
    model = Ranker(state, int(state["moved"].numel()), arm)
    model.load_state_dict(state)
    return model.eval()
