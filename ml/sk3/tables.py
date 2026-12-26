"""Render the study directly from the committed aggregate records."""

import json

from ml.sk3.data import DOC


def main():
    def read(name):
        return json.loads((DOC / f"{name}.json").read_bytes())

    out = [
        "# CC-SK3 evidence and retrieval ledger",
        "",
        "Joint is the SK1 baseline on visible inputs. On masked inputs all neural "
        "backbones were retrained and SK3 denotes head transfer. Coverage is the "
        "fraction of 920 codes in the union of top fives. Times are warm medians "
        "in milliseconds for one query with cached representations.",
        "",
    ]
    for task in ["full", "short", "masked"]:
        z = read("results")[task]
        lo, hi = z["candidate_ci"]
        out.extend(
            [
                f"## {task} · {z['n']} occupations",
                "",
                f"Mean shortlist size {z['candidates']:.2f}, candidate recall "
                f"{z['candidate_recall']:.5f} [{lo:.5f}, {hi:.5f}]. Full scoring retains all 920.",
                "",
                "Method | MRR | Recall@5 | NDCG@5 | Support | Omitted | Coverage | ms "
                "| 95% CI for SK3 minus method MRR",
                "---|" * 8 + "---",
            ]
        )
        for name, r in z["methods"].items():
            lo, hi = r["gain_ci"]["MRR"]
            scores = " | ".join(
                f"{r[k]:.5f}"
                for k in ["MRR", "R5", "NDCG5", "support", "omitted", "coverage", "ms"]
            )
            out.append(f"{name} | {scores} | [{lo:.5f}, {hi:.5f}]")
        out.append("")
    lock = read("lock")
    out.extend(
        [
            "## Training",
            "",
            "Model | Best epoch | Validation MRR | Final epoch CE | Seconds",
            "---|---:|---:|---:|---:",
        ]
    )
    for runs in [*lock["arms"].values(), lock["controls"]]:
        for z in runs:
            out.append(
                f"{z['name']} | {z['epoch']} | {z['validation']:.6f} | "
                f"{z['curve'][-1][0]:.5f} | {z['seconds']:.3f}"
            )
    out.extend(
        [
            "",
            "## Fictional checks",
            "",
            "Profile | Encoded | SK1 first | SK3 first | Top-five matches before → after",
            "---|---:|---|---|---:",
        ]
    )
    for name, row in read("cases")["cases"].items():
        a, b = row["SK1"], row["SK3"]
        out.append(
            f"{name} | {len(row['encoded'])} | {a['top'][0]['title']} | "
            f"{b['top'][0]['title']} | {a['count']} → {b['count']}"
        )
    (DOC / "tables.md").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
