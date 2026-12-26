"""Do three questions chosen by the ranker help a student who gave only two skills?

Development occupations only. The simulated student says yes only to what their own occupation
lists, so this is an upper estimate. It says nothing about how real students answer.
"""

import json
import random

import torch
from safetensors.torch import load_file

from backend.app.services.ranking.questions import askable, informative
from evaluation.ranking import CLOSE, by_origin, gap, interval
from ml.data import CONTEXT, LENGTH, LOCK, MODEL, RECORDS, digest, load, pad, partition, probes
from ml.model import restore
from ml.train import ndcg, predict, without

ASKED = 3


@torch.no_grad()
def main():
    torch.set_num_threads(4)
    blob = (MODEL / "model.safetensors").read_bytes()
    if digest(blob) != json.loads(LOCK.read_bytes())["checkpoint"]:
        raise SystemExit("These figures describe the published model only.")
    model = restore(load_file(MODEL / "model.safetensors"))
    panel = load()
    origins = sorted(partition(len(panel.codes))["development"])
    skills, context, y = probes(panel, origins, 777)["two"]
    before = predict(model, skills, context)
    observed, grades = model.observed, panel.grades[y]
    allowed = askable(panel.nodes, observed)
    rng = random.Random(781)
    popular = (observed.sum(1) * allowed).argsort(descending=True).tolist()
    methods = {
        "informative": lambda s, free: informative(s, observed, free, ASKED),
        "popular": lambda s, free: [i for i in popular[:50] if free[i]][:ASKED],
        "random": lambda s, free: rng.sample(free.nonzero().flatten().tolist(), ASKED),
    }
    base = ndcg(without(before, y), grades)
    result = dict(queries=len(y), before=base.mean().item())
    gain = {"nothing": 0 * base}
    for name, choose in methods.items():
        held, wanted, yes = [], [], 0
        for k, j in enumerate(y.tolist()):
            stated = [i for i in skills[k].tolist() if i >= 0]
            free = allowed.clone()
            free[stated] = False
            told = [i for i in choose(before[k], free) if observed[i, j]]
            yes += len(told)
            held.append(stated + [i for i in told if panel.nodes[i]["kind"] != "DWA"])
            wanted.append([i for i in told if panel.nodes[i]["kind"] == "DWA"])
        after = ndcg(without(predict(model, pad(held, LENGTH), pad(wanted, CONTEXT)), y), grades)
        gain[name] = after - base
        result[name] = dict(ndcg=after.mean().item(), yes_per_student=yes / len(y))
    for other in ("nothing", "popular", "random"):
        delta = (gain["informative"] - gain[other]).double().numpy()
        result[f"informative minus {other}"] = interval(
            by_origin(delta, y), tail=1.25 / 2, seed=1111
        )
    print(json.dumps(result, indent=1))
    if gap(result, json.loads((RECORDS / "questions.json").read_bytes())) > CLOSE:
        raise SystemExit("These figures differ from the published record.")


if __name__ == "__main__":
    main()
