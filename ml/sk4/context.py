"""The bounded CC-SK4 context adjustment, kept as a comparison baseline."""

import json
from collections import defaultdict
from functools import lru_cache

from backend.app.services.context_graph import DOC
from backend.app.services.context_rank import strengths

ROLES = {
    "field": 0.5,
    "subject": 0.5,
    "knowledge": 1.0,
    "interest": 2.0,
    "activity": 2.0,
    "domain": 2.0,
    "career": 2.0,
    "learning": 2.0,
}


def adjustment(choices, codes):
    import torch

    if not choices:
        return torch.zeros(len(codes))
    by_role = defaultdict(set)
    ids = strengths()
    for role, key in choices:
        if role not in ROLES or key not in ids:
            raise ValueError("Unsupported context")
        by_role[role].add(key)
    values = torch.zeros(len(codes))
    denom = sum(ROLES[r] for r in by_role)
    for role, keys in sorted(by_role.items()):
        for k in sorted(keys):
            col = torch.tensor([ids[k].get(c, (0.0,))[0] for c in codes])
            values += col * (ROLES[role] / len(keys) / denom)
    return values


@lru_cache(maxsize=1)
def coefficient():
    lock = json.loads((DOC / "lock.json").read_bytes())
    if lock["selected"] != 8:
        raise ValueError("Unexpected context coefficient")
    return lock["selected"]
