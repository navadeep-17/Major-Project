"""Render archived measurements only."""

import json

from backend.app.services.context_graph import DOC


def main():
    r = json.loads((DOC / "results.json").read_bytes())
    text = [
        "# CC-SK4 retrieval results",
        "",
        "All methods score 920 codes. Coverage counts distinct codes across the "
        "first five. Context and skill scores average observed support among those five. "
        "The interval is a paired 95% bootstrap for SK4 minus each row.",
        "",
    ]

    def fmt(values):
        return " | ".join(f"{v:.5f}" for v in values)

    for task in ["full", "short"]:
        text.extend(
            [
                f"## {task} · 408 origins",
                "",
                "Method | P@5 | R@5 | NDCG@5 | MRR | Skill | Context | Coverage | Δ context CI",
                "---|" * 8 + "---",
            ]
        )
        for name, s in r[task].items():
            low, high = s["delta"]["interval"][5]
            text.append(
                f"{name} | {fmt(s['mean'])} | {s['coverage']:.5f} | [{low:.5f}, {high:.5f}]"
            )
        text.append("")
    text.extend(
        [
            "## Four skills by SOC prefix",
            "",
            "SOC | n | SK3 MRR | SK4 MRR | SK3 support | SK4 support | SK3 context | SK4 context",
            "---|" * 7 + "---",
        ]
    )
    for k, g in r["groups"].items():
        vals = [g[name][i] for i in range(3, 6) for name in ("sk3", "sk4")]
        text.append(f"{k} | {g['n']} | {fmt(vals)}")
    text.extend(
        [
            "",
            "## Paired fictional task choices",
            "",
            "Task | First occupation | Context points | Own vs swapped mean support across pair",
            "---|---|---|---",
        ]
    )
    log = json.loads((DOC / "workflow.json").read_bytes())
    for i, (label, first, points) in enumerate(log["first"]):
        pair = r["pairs"][i // 2]
        text.append(f"{label} | {first} | {points:g} | {pair['own']:.2f} vs {pair['cross']:.2f}")
    (DOC / "tables.md").write_text("\n".join(text) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
