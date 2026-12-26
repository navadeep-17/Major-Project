"""Recompute deployed scores by hand from the frozen tensors and compare with the service.

The reference path never calls the model's forward pass. It rebuilds the student vector, both
branches, the standardized joint logit and direct evidence in float64 from stored weights.
"""

import argparse
import hashlib
import json

import torch

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.schemas.profiles import StudentProfile
from backend.app.services.ranking.inspection import decompose, neighbours
from backend.app.services.ranking.skills import bundle, features, published, reviewed, score
from evaluation.cases import CASES, profile
from ml.sk10.data import DOC
from ml.sk10.model import FEATURES

EXAMPLE = ("Programming|Structured query language SQL|Python", "Design software applications.")


def by_hand(state, skills, context):
    w = {k: v.double() if v.is_floating_point() else v for k, v in state.items()}
    jobs, kinds = len(w["typed"]), w["kind"]
    concept = w["entity"][jobs:]
    observed = torch.zeros(len(kinds), jobs, dtype=torch.double)
    weight = observed.clone()
    j, i = w["links"]
    observed[i, j], weight[i, j] = 1, w["strength"]
    idf = 1 + torch.log((jobs + 1) / (observed.sum(1) + 1))
    size = observed.sum(0)
    correction = (size.median() / size).sqrt().clamp(max=1)
    # Student: rarity-primed attention over skills plus the mean of confirmed context.
    e = concept[skills]
    pool = torch.softmax(e @ w["attend.weight"][0] + idf[skills].log(), 0)
    h = w["skill.weight"] @ (pool @ e) + w["skill.bias"]
    if context:
        h = h + w["context.weight"] @ concept[context].mean(0)
    p = torch.tanh(h)
    # Graph branch: attention over present relations, then a residual typed message.
    root = w["entity"][:jobs] @ w["root.weight"].T
    message = torch.tanh(w["typed"] @ w["message.weight"].T + w["message.bias"])
    energy = torch.exp(w["relation"] @ p) * w["present"]
    attention = energy / energy.sum(1, keepdim=True)
    occupation = root + (attention[..., None] * message).sum(1)
    gcn = (p * occupation) @ w["head_gcn"]
    # Factor branch: occupation factors generated from the same neighbourhood.
    factor = w["typed"].flatten(1) @ w["factor.weight"].T
    factor = factor / factor.norm(dim=1, keepdim=True) * 2**0.5
    gmf = (p * factor) @ w["head_gmf"]
    raw = gcn + gmf
    scale = torch.log1p(torch.exp(w["scale"]))
    neural = scale * (raw - raw.mean()) / raw.std(correction=0)

    def share(ids, table):
        return (idf[ids] @ table[ids]) / idf[ids].sum() if ids else torch.zeros(jobs)

    general = [k for k in skills if kinds[k] == 0]
    rated = (idf[general] @ weight[general]) / idf[skills].sum() if general else torch.zeros(jobs)
    f = [
        share(skills, observed) * len(skills) / (len(skills) + 2),
        rated,
        share([k for k in context if kinds[k] == 2], weight),
        share([k for k in context if kinds[k] == 3], observed),
    ]
    coefficients = 2 * torch.log1p(torch.exp(w["evidence"]))
    return neural + sum(c * v * correction for c, v in zip(coefficients, f, strict=True))


def run():
    torch.set_num_threads(1)
    snapshot = CatalogueRepository(get_settings().catalogue_path).snapshot()
    model, data, checkpoint = bundle(snapshot.generation)
    state = model.state_dict()
    digest = hashlib.sha256()
    worst = 0.0
    count = 0
    for case in [("Worked example", *EXAMPLE), *CASES]:
        student = StudentProfile.model_validate(profile(*case[1:]))
        found, _ = features(student, data["nodes"])
        choices, _ = reviewed(student, data["nodes"])
        skills = [i for i, (field, _) in found.items() if field == "skills"]
        if not skills:
            continue
        scores, trace = score(model, found, choices)
        context = list(dict.fromkeys(i for _, i in choices))
        reference = by_hand(state, skills, context)
        worst = max(worst, (scores.double() - reference).abs().max().item())
        order = scores.argsort(descending=True, stable=True)
        for j in order[:8].tolist():
            decompose(
                model, trace, data["nodes"], found, choices, data["codes"][j], j, scores[j].item()
            )
        if not count:
            # Every stored neighbourhood must follow from the graph links, for all occupations.
            links = sum(
                g.count
                for j in range(len(data["codes"]))
                for g in neighbours(model, trace, data["nodes"], j)
            )
            assert links == model.links.size(1), "Graph links differ from the stored tensors"
        digest.update(json.dumps([data["codes"][j] for j in order[:8]]).encode())
        count += 1
        if case[0] == "Worked example":
            j = int(order[0])
            titles = {s.occupation_id: s.title for s in snapshot.summaries}
            example = decompose(
                model, trace, data["nodes"], found, choices, data["codes"][j], j, scores[j].item()
            ).model_dump()
            example["title"] = titles[data["codes"][j]]
    assert worst < 1e-4, f"Independent arithmetic differs by {worst}"
    return dict(
        checkpoint=checkpoint,
        profiles=count,
        candidates=len(data["codes"]),
        max_error=worst,
        links=links,
        rankings=digest.hexdigest(),
        features=list(FEATURES),
        example=example,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true", help="Write the published trace")
    args = parser.parse_args()
    result = run()
    path = DOC / "trace.json"
    if args.record and not published(result["checkpoint"]):
        raise SystemExit("Only the published model may be recorded.")
    if args.record:
        path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8", newline="\n")
    expected = json.loads(path.read_bytes())
    # A model trained on this computer has its own rankings. Its arithmetic must still hold.
    ours = published(result["checkpoint"])
    stable = ("profiles", "candidates", *(("checkpoint", "rankings") if ours else ()))
    if any(result[k] != expected[k] for k in stable):
        raise SystemExit("Deployed rankings differ from the published trace.")
    summary = {k: result[k] for k in (*stable, "checkpoint", "max_error", "links")} | {
        "published": ours
    }
    e = result["example"]
    summary["example"] = {k: e[k] for k in ("title", "gcn", "gmf", "evidence", "score")}
    print(json.dumps(summary, indent=2))
