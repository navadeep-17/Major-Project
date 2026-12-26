"""Check that the served model still gives its frozen scores for all 920 occupations.

The record was taken from CC-SK10 before the repository was reorganised in December 2026. It
covers 36 fictional students: a digest of every score, of the full order and of the student,
GCN and GMF tensors.
"""

import argparse
import json
from hashlib import sha256

import torch

from backend.app.core.config import get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services.ranking.inference import bundle, features, published, reviewed, score
from evaluation.cases import CASES, EXTRA, profile
from ml.data import RECORDS

PATH = RECORDS / "parity.json"
PARTS = ("student", "attention", "root", "message", "factor", "gcn", "gmf", "raw", "neural")


def sha(tensor):
    return sha256(tensor.contiguous().numpy().tobytes()).hexdigest()


def measure():
    torch.set_num_threads(1)
    snapshot = CatalogueRepository(get_settings().catalogue_path).snapshot()
    model, data, checkpoint = bundle(snapshot.generation)
    rows = []
    for name, terms, label in CASES + EXTRA:
        student = profile(terms, label)
        found, _ = features(student, data["nodes"])
        choices, _ = reviewed(student, data["nodes"])
        scores, trace = score(model, found, choices)
        order = scores.argsort(descending=True, stable=True)
        parts = {k: sha(trace[k]) for k in PARTS}
        top = [data["codes"][j] for j in order[:8]]
        rows.append(dict(case=name, scores=sha(scores), order=sha(order), top=top, parts=parts))
    return dict(checkpoint=checkpoint, candidates=len(data["codes"]), profiles=rows)


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    ours, theirs = measure(), json.loads(PATH.read_bytes())
    if not published(ours["checkpoint"]):
        print("This computer trained its own model, so the published scores do not apply.")
        return
    pairs = list(zip(ours["profiles"], theirs["profiles"], strict=True))
    exact = sum(a == b for a, b in pairs)
    same = [a["order"] == b["order"] for a, b in pairs]
    total = len(same)
    print(f"{sum(same)} of {total} full orders match, {exact} of {total} match bit for bit")
    if ours["candidates"] != theirs["candidates"] or not all(same):
        raise SystemExit("The ranking changed.")


if __name__ == "__main__":
    main()
