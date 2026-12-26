"""Read-only diagnosis using the previous fictional inputs and public graph."""

import json

import torch

from backend.app.services.context_graph import DOC, graph
from backend.app.services.context_rank import strengths
from ml.sk2.pretrain import geometry as stats
from ml.sk4.study import load


@torch.no_grad()
def main():
    m, d = load()
    old = json.loads((DOC.parent / "sk3/cases.json").read_bytes())["cases"]
    ids = {n["name"]: i for i, n in enumerate(d["nodes"])}
    report = {}
    ps = []
    for name, profile in old.items():
        x = torch.tensor([sorted(ids[n] for n in profile["encoded"])])
        t = {}
        scores = m(x, t)
        j = int(scores.argmax())
        assert d["codes"][j] == profile["SK3"]["top"][0]["code"]
        ps.append(t["student"][0])
        report[name] = dict(
            first=d["codes"][j],
            graph=t["graph_score"][0, j].item(),
            factor=t["gmf_score"][0, j].item(),
            bonus=t["bonus"][0, j].item(),
            bonus_sd=t["bonus"].std().item(),
            neural_sd=t["neural"].std().item(),
            gate=m.head.gate(t["student"]).sigmoid().item(),
            score=scores[0, j].item(),
        )
    cols = strengths()
    counts = {}
    for kind in ["Knowledge", "DWA"]:
        mat = torch.tensor(
            [
                [round(v.get(c, (0.0,))[0], 3) for c in d["codes"]]
                for k, v in cols.items()
                if graph()["nodes"][k]["kind"] == kind
            ]
        ).T
        counts[kind] = dict(
            columns=mat.size(1), covered=int(mat.any(1).sum()), unique=len(torch.unique(mat, dim=0))
        )
    study = dict(
        cases=report,
        context=counts,
        mechanical_electrical_cosine=float(torch.cosine_similarity(ps[2], ps[3], dim=0)),
        roots=stats(m.neural.entity[:920]),
        relation_means=stats(
            m.neural.means[:, :, :32].sum(1) / m.neural.present.sum(1, keepdim=True)
        ),
    )
    (DOC / "diagnosis.json").write_text(
        json.dumps(study, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
