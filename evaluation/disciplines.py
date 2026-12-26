"""Do fictional students see careers from families their own discipline would recognise?

Expected families were written before any CC-SK10 output was viewed. They are the author's
judgement, not labels, and they never reach a model. This is a sanity check on behaviour.
"""

import json

import torch

from backend.app.services.ranking.skills import features
from evaluation.cases import CASES, EXTRA, profile
from ml.sk4.context import adjustment, coefficient
from ml.sk10.data import CONTEXT, DOC, LENGTH, WORK, load, pad
from ml.sk10.report import deployed

# 2018 SOC major groups. Cases without a clear discipline are printed but never counted.
EXPECTED = {
    "Computer Science": "15",
    "Software Engineering": "15",
    "Artificial Intelligence": "15",
    "Data Science": "15",
    "AI and Data Science": "15",
    "Cybersecurity": "15",
    "Electronics and Communication": "17 49",
    "Electronics": "17 49",
    "Electrical Engineering": "17",
    "Mechanical Engineering": "17",
    "Civil Engineering": "17",
    "Commerce and Finance": "11 13",
    "Healthcare and Life Sciences": "19 29 31",
    "Healthcare": "29 31",
    "Agriculture": "19 45",
    "Arts and Design": "27",
    "Humanities": "19 25 27",
    "Interdisciplinary": "15 19 29",
}


@torch.no_grad()
def main():
    from safetensors.torch import load_file

    from ml.sk10.model import restore

    torch.set_num_threads(1)
    panel = load()
    lookup = {n["uid"]: i for i, n in enumerate(panel.nodes)}
    base = panel.nodes[:8724]
    old = deployed()
    new = restore(load_file(WORK / "model.safetensors"))
    from backend.app.core.config import get_settings
    from backend.app.repositories.catalogue import CatalogueRepository

    snapshot = CatalogueRepository(get_settings().catalogue_path).snapshot()
    titles = {s.occupation_id: s.title for s in snapshot.summaries}
    rows = []
    for name, terms, label in CASES + EXTRA:
        student = profile(terms, label)
        found, _ = features(student, base)
        if not found:
            continue
        ids = list(found)
        keys = [(c.role, c.key) for c in student.contexts]
        context = [lookup[k] for _, k in keys if k in lookup]
        scores = {
            "CC-SK4": old(torch.tensor([ids]))[0] + coefficient() * adjustment(keys, panel.codes),
            "CC-SK10": new(pad([ids], LENGTH), pad([context], CONTEXT))[0],
        }
        row = dict(case=name, skills=[panel.nodes[i]["name"] for i in ids], context=label)
        wanted = EXPECTED.get(name, "").split()
        for method, s in scores.items():
            top = [panel.codes[j] for j in s.argsort(descending=True, stable=True)[:8]]
            row[method] = dict(
                titles=[titles[c] for c in top],
                fit=sum(c[:2] in wanted for c in top) / 8 if wanted else None,
            )
        rows.append(row)
    for row in rows:
        print(f"\n{row['case']} · {', '.join(row['skills'])} · {row['context'] or 'no context'}")
        for method in ("CC-SK4", "CC-SK10"):
            print(f"  {method:<8}{row[method]['fit']}  {' | '.join(row[method]['titles'])}")
    counted = [r for r in rows if r["CC-SK4"]["fit"] is not None]
    summary = {m: sum(r[m]["fit"] for r in counted) / len(counted) for m in ("CC-SK4", "CC-SK10")}
    print("\n", len(counted), summary)
    (DOC / "disciplines.json").write_text(
        json.dumps(dict(expected=EXPECTED, mean=summary, cases=rows), indent=1) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
