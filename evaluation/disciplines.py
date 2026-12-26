"""Do fictional students see careers from families their own discipline would recognise?

Expected families were written before any CC-SK10 output was viewed. They are the author's
judgement, not labels, and they never reach a model. This is a sanity check on behaviour.
"""

import json

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services.ranking.inference import bundle, features, published, reviewed, score
from evaluation.cases import CASES, EXTRA, profile
from ml.data import RECORDS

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


def main():
    snapshot = CatalogueRepository(get_settings().catalogue_path).snapshot()
    model, data, checkpoint = bundle(snapshot.generation)
    titles = {s.occupation_id: s.title for s in snapshot.summaries}
    record = json.loads((RECORDS / "disciplines.json").read_bytes())
    past = [row["CC-SK10"] for row in record["cases"]]
    rows = []
    for name, terms, label in CASES + EXTRA:
        student = profile(terms, label)
        found, _ = features(student, data["nodes"])
        choices, _ = reviewed(student, data["nodes"])
        scores, _ = score(model, found, choices)
        top = [data["codes"][j] for j in scores.argsort(descending=True, stable=True)[:8]]
        wanted = EXPECTED.get(name, "").split()
        fit = sum(c[:2] in wanted for c in top) / 8 if wanted else None
        rows.append(dict(titles=[titles[c] for c in top], fit=fit))
        print(f"\n{name} · {terms.replace('|', ', ')} · {label or 'no context'}")
        print(f"  {fit}  {' | '.join(rows[-1]['titles'])}")
    counted = [r["fit"] for r in rows if r["fit"] is not None]
    print(f"\n{len(counted)} students counted, mean {sum(counted) / len(counted):.3f}")
    if published(checkpoint) and rows != past:
        raise SystemExit("These lists differ from the published record.")


if __name__ == "__main__":
    main()
