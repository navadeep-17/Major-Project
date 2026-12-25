"""Split one CC-SK10 score into its additive parts. Request-local and never persisted."""

import math

from backend.app.schemas.guidance import ScoreTrace
from backend.app.services.ranking import ModelUnavailable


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
