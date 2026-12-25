"""Confirm the rebuilt CC-SK4 baseline still gives its 36 published score vectors exactly."""

import hashlib
import json

import torch

from backend.app.services.ranking.skills import features
from evaluation.cases import CASES, EXTRA, profile
from ml.sk4.context import adjustment, coefficient
from ml.sk10.data import WORK
from ml.sk10.report import deployed


def main():
    torch.set_num_threads(1)
    model = deployed()
    data = json.loads((WORK.parent / "cc-sk3/mapping.json").read_bytes())
    report = bytearray()
    with torch.inference_mode():
        for i, (_, terms, label) in enumerate(CASES + EXTRA):
            p = profile(terms, label)
            ids = list(features(p, data["nodes"])[0])
            scores = model(torch.tensor([ids]))[0] + coefficient() * adjustment(
                [(c.role, c.key) for c in p.contexts], data["codes"]
            )
            if len(scores) != 920 or not scores.isfinite().all():
                raise ValueError("Invalid score panel")
            digest = hashlib.sha256(
                scores.numpy().tobytes()
                + scores.argsort(descending=True, stable=True).numpy().tobytes()
            ).hexdigest()
            report.extend(f"{i} {digest}\n".encode())
    result = hashlib.sha256(report).hexdigest()
    print(len(CASES + EXTRA), result)
    if result != "40d76b27c1b7ff6c8078d0439f5575620089fd2a528579f8141f951f7406f950":
        raise ValueError("CC-SK4 scores differ from release 8514cfe. Check numerical environment.")


if __name__ == "__main__":
    main()
