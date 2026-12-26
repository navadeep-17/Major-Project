"""Split one CC-SK10 score into its additive parts. Request-local and never persisted."""

import math

from backend.app.schemas.guidance import LinkGroup, ScoreTrace
from backend.app.services.ranking import ModelUnavailable

SPLIT = {
    # O*NET files these kinds under two headings, told apart by the element id.
    "Interest": {"1.B.1": 0, "1.B.3": 1},
    "Skill": {"2.A": 2, "2.B": 3},
}
WHOLE = {"Activity": 4, "Software": 5, "Knowledge": 6, "DWA": 7}
SAMPLE = 5


def relation_of(node):
    if node["kind"] in WHOLE:
        return WHOLE[node["kind"]]
    for prefix, r in SPLIT[node["kind"]].items():
        if node["element_id"].startswith(prefix + "."):
            return r
    raise ModelUnavailable


def neighbours(model, trace, nodes, j):
    """The links behind one career's graph score. Refused unless they rebuild what was scored."""
    from ml.sk10.data import RELATIONS

    concept = model.entity[model.jobs :]
    groups = [[] for _ in RELATIONS]
    for i in model.observed[:, j].nonzero().flatten().tolist():
        groups[relation_of(nodes[i])].append(i)
    rows = []
    for r, ids in enumerate(groups):
        if bool(ids) != bool(model.present[j, r]):
            raise ModelUnavailable
        if not ids:
            continue
        stored = model.typed[j, r, : concept.size(1)]
        if (concept[ids].mean(0) - stored).abs().max() > 1e-5:
            raise ModelUnavailable
        # Highest O*NET importance first, then the rarest.
        ids.sort(key=lambda i: (-model.weight[i, j].item(), -model.idf[i].item(), i))
        rows.append(
            LinkGroup(
                relation=RELATIONS[r],
                count=len(ids),
                examples=[nodes[i]["name"] for i in ids[:SAMPLE]],
                score=(trace["student"][0] @ model.relation[r].detach()).item(),
                attention=trace["attention"][0, j, r].item(),
                vector=model.relation[r].tolist(),
            )
        )
    return rows


def decompose(model, trace, nodes, found, choices, code, j, score):
    from ml.sk10.data import RELATIONS
    from ml.sk10.model import FEATURES

    scale, std = trace["scale"].item(), trace["std"][0].item()
    branches = {}
    for name in ("gcn", "gmf"):
        logits = trace[name][0]
        # Centring each branch separately keeps the two parts additive.
        branches[name] = scale * (logits[j] - logits.mean()).item() / std
    features = dict(zip(FEATURES, trace["features"][0, j].tolist(), strict=True))
    weights = dict(zip(FEATURES, trace["weights"].tolist(), strict=True))
    evidence = {k: features[k] * weights[k] for k in FEATURES}
    learned = branches["gcn"] + branches["gmf"]
    reconstructed = learned + sum(evidence.values())
    if not math.isclose(score, reconstructed, abs_tol=1e-4, rel_tol=0):
        raise ModelUnavailable
    attention = trace["attention"][0, j]
    context = [i for i, (field, _) in found.items() if field != "skills"]
    context += [i for _, i in choices]
    return ScoreTrace(
        occupation_id=code,
        concepts=[nodes[i]["name"] for i, (field, _) in found.items() if field == "skills"],
        pool=trace["pool"][0].tolist(),
        context=[nodes[i]["name"] for i in dict.fromkeys(context)],
        student=trace["student"][0].tolist(),
        root=trace["root"][j].tolist(),
        attention=dict(zip(RELATIONS, attention.tolist(), strict=True)),
        neighborhood=(attention @ trace["message"][j]).tolist(),
        factor=trace["factor"][j].tolist(),
        raw_gcn=trace["gcn"][0, j].item(),
        raw_gmf=trace["gmf"][0, j].item(),
        mean=trace["mean"][0].item(),
        std=std,
        scale=scale,
        gcn=branches["gcn"],
        gmf=branches["gmf"],
        learned=learned,
        size_correction=model.discount[j].item(),
        features=features,
        weights=weights,
        evidence=evidence,
        score=score,
        reconstructed=reconstructed,
    )
