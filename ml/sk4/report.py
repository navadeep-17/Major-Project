"""Evaluate locked configuration and the five predeclared counterfactual pairs."""

import json

import numpy as np
import torch
from torch.nn.functional import normalize

from backend.app.schemas.profiles import StudentProfile
from backend.app.services.context_graph import DOC, WORK, graph
from backend.app.services.context_rank import strengths
from backend.app.services.embeddings import encode, local_encoder
from backend.app.services.ranking.skills import features
from ml.sk2.source import sha
from ml.sk3.fit import historical
from ml.sk3.model import standardize
from ml.sk3.report import latency, top
from ml.sk4.context import adjustment, coefficient
from ml.sk4.study import inputs, load, metrics, write


def pairs(m, d):
    keys = {v["name"]: k for k, v in graph()["nodes"].items() if v["kind"] == "DWA"}
    out = []
    for line in (DOC / "protocol.md").read_text(encoding="utf-8").splitlines()[-5:]:
        text, labels = line[3:].split(" — ")
        skills = [dict(name=n, possession="has_skill") for n in text.split(", ")]
        ids, excluded = features(StudentProfile(skills=skills), d["nodes"])
        assert not excluded
        x = torch.tensor([list(ids)])
        trace = {}
        s = m(x, trace)[0]
        tasks = [keys[label] for label in labels.split(" / ")]
        support = torch.stack([adjustment([("activity", k)], d["codes"]) for k in tasks])
        scores = s + coefficient() * support
        order = top(scores)
        own = support.gather(1, order).mean().item()
        cross = support.flip(0).gather(1, order).mean().item()
        cases = []
        for i, k in enumerate(tasks):
            j = order[i, 0]
            code = d["codes"][j]
            cases.append(
                dict(
                    key=k,
                    label=graph()["nodes"][k]["name"],
                    top=[d["codes"][idx] for idx in order[i]],
                    scores=scores[i, order[i]].tolist(),
                    rows=[strengths()[k].get(d["codes"][idx], (0, None))[1] for idx in order[i]],
                    attention=trace["weights"][0, j].tolist(),
                    aggregate=trace["aggregate"][0, j].tolist(),
                    gmf=trace["gmf"][0, j].tolist(),
                    gcn=trace["gcn"][0, j].tolist(),
                    evidence=trace["bonus"][0, j].item(),
                    context=(scores[i, j] - s[j]).item(),
                    sk3=s[j].item(),
                    first=code,
                )
            )
        out.append(
            dict(
                skills=skills,
                encoded=[d["nodes"][i]["name"] for i in x[0]],
                student=trace["student"][0].tolist(),
                own=own,
                cross=cross,
                passed=own > cross and not torch.equal(order[0], order[1]),
                cases=cases,
            )
        )
    return out


def hidden(s, a, y):
    ids = top(s.scatter(1, y[:, None], -torch.inf))
    return a.gather(1, ids).any(1).double()


@torch.no_grad()
def main():
    m, d = load()
    lock = json.loads((DOC / "lock.json").read_bytes())
    assert all(
        sha(DOC / f) == lock[k] for f, k in [("protocol.md", "protocol"), ("graph.json", "graph")]
    )
    assert not (DOC / "results.json").exists()
    assert sha(WORK / "reserved.json") == lock["reserved"]
    rows = json.loads((WORK / "reserved.json").read_bytes())
    x, y, k, a, c = inputs(rows, d["codes"])
    n = len(y)
    scale = coefficient()
    probes = pairs(m, d)
    print([(r["own"], r["cross"]) for r in probes], flush=True)
    v = torch.tensor(encode(local_encoder(), [z["name"] for z in d["nodes"]]))
    roots = normalize(m.evidence.visible.T.float() @ v)
    codes = d["codes"]
    seed = torch.Generator().manual_seed(4402)
    perm = torch.randperm(len(codes), generator=seed)
    idx = np.random.default_rng(4403).integers(n, size=(2000, n))
    out = {}

    def record(values):
        return dict(
            mean=values.mean(0).tolist(),
            interval=np.percentile(values[idx].mean(1), [2.5, 97.5], axis=0).T.tolist(),
        )

    for task, q in [("full", x), ("short", x[:, :1])]:
        t = {}
        base = m(q, t)
        assert torch.equal(base, base + adjustment([], codes))
        h = m.evidence(q)[:, :, 0]
        scores = {
            "SK3": base,
            "SK4": base + scale * c,
            "direct": h,
            "MiniLM": normalize(v[q].mean(1)) @ roots.T,
            "context": c,
            "enriched": h + c,
            "GCN": standardize(t["graph_score"]) + scale * c,
            "GMF": standardize(t["gmf_score"]) + scale * c,
            "neural": standardize(t["neural"]) + scale * c,
            "permuted": base + scale * c[:, perm],
            "knowledge_only": base + scale * k,
            "activity_only": base + scale * a,
        }
        for arm in ("free", "randomized"):
            scores[arm] = standardize(historical(arm)(q)) + scale * c
        ref = metrics(scores["SK4"], y, h, c).numpy()
        report = {}
        for name, s in scores.items():
            vals = metrics(s, y, h, c).numpy()
            report[name] = dict(
                **record(vals),
                delta=record(ref - vals),
                coverage=top(s).unique().numel() / len(codes),
            )
        out[task] = report
        print(task, report["SK3"]["mean"], report["SK4"]["mean"], flush=True)
        if task == "full":
            changes = {
                key: int(
                    (
                        top(m.head(t[key], t["student"], t["evidence"]) + scale * c)
                        != top(scores["SK4"])
                    )
                    .any(1)
                    .sum()
                )
                for key in ("graph_score", "gmf_score")
            }
            soc = np.array([codes[j][:2] for j in y])
            prev = metrics(base, y, h, c).numpy()
            out["groups"] = {
                g: dict(
                    n=int((soc == g).sum()),
                    sk3=prev[soc == g].mean(0).tolist(),
                    sk4=ref[soc == g].mean(0).tolist(),
                )
                for g in sorted(set(soc))
            }
            # No DWA used to produce either order.
            hits = torch.stack([hidden(base, a, y), hidden(base + scale * k, a, y)], 1).numpy()
            out["masked"] = record(np.column_stack([hits, hits[:, 1] - hits[:, 0]]))
    opts = [("knowledge", rows[0][2]), ("activity", rows[0][3])]
    out["ms"] = {
        "SK3": latency(m, x),
        "SK4": latency(lambda q: m(q) + scale * adjustment(opts, codes), x),
    }
    out["pairs"] = probes
    out["changes"] = changes
    delta = out["full"]["SK3"]["delta"]
    gain = delta["mean"]
    out["checks"] = dict(
        n=n >= 150,
        context=gain[5] >= 0.10 and delta["interval"][5][0] > 0,
        mrr=gain[3] >= -0.01,
        skill=gain[4] >= -0.05,
        short=out["short"]["SK3"]["delta"]["mean"][5] >= 0.05,
        hidden=out["masked"]["mean"][2] >= -0.03,
        participation=min(changes.values()) > 0,
        time=out["ms"]["SK4"] < 50,
        pairs=sum(z["passed"] for z in probes) >= 3,
    )
    print(out["checks"], out["masked"], out["ms"])
    write("results.json", out)


if __name__ == "__main__":
    main()
