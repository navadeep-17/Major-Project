"""Which yes or no question would tell the leading careers apart best?

The ranker is trained so that its softmax spreads belief over careers. A concept that about half
of that belief lists has the least predictable answer, so asking about it teaches the most. No
rule mentions a discipline, and nothing is assumed until the student answers.
"""

import torch

KINDS = ("Skill", "Software", "DWA")
LEAST = 1e-6
COMMON = 5  # Fewer careers than this list it, so most students would only answer no.


def askable(nodes, observed):
    return torch.tensor([n["kind"] in KINDS for n in nodes]) & (observed.sum(1) >= COMMON)


def informative(scores, observed, allowed, count):
    """Greedy joint entropy: each question splits what the earlier ones leave together."""
    groups = [scores.softmax(0)]
    allowed = allowed.clone()
    chosen = []
    for _ in range(count):
        gain = torch.zeros(len(observed))
        for belief in groups:
            whole, yes = belief.sum(), observed @ belief
            no = (whole - yes).clamp_min(0)
            gain += torch.xlogy(whole, whole) - torch.xlogy(yes, yes) - torch.xlogy(no, no)
        gain = gain.masked_fill(~allowed, -torch.inf)
        best = int(gain.argmax())
        if gain[best] < LEAST:  # Nothing left to ask, or every answer is already known.
            break
        chosen.append(best)
        allowed[best] = False
        groups = [g * side for g in groups for side in (observed[best], 1 - observed[best])]
    return chosen
