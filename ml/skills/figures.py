"""Generate review figures from the published aggregates alone."""

import json

from ml.skills.data import DOC


def main():
    runs = json.loads((DOC / "lock.json").read_text(encoding="utf-8"))["runs"]
    results = json.loads((DOC / "results.json").read_text(encoding="utf-8"))["summary"]
    arms = ["gcn", "gmf", "joint", "free", "randomized"]
    colors = dict(zip(arms, ["#14529c", "#993969", "#00765a", "#6b6474", "#996320"], strict=True))
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="780"'
        ' viewBox="0 0 960 780"><rect width="100%" height="100%" fill="white"/>'
        '<g font-family="sans-serif" font-size="15" fill="#17334a">'
    ]

    def label(x, y, text):
        svg.append(f'<text x="{x}" y="{y}">{text}</text>')

    def line(points, color, width=2):
        svg.append(
            f'<polyline fill="none" stroke="{color}" stroke-width="{width}" points="{points}"/>'
        )

    label(
        25,
        30,
        "CC-SK1   /   Three-seed means   /   2,753 training queries and 460 validation queries",
    )
    for i, arm in enumerate(arms):
        x = 60 + 175 * i
        line(f"{x},62 {x + 30},62", colors[arm], 4)
        label(x + 36, 67, arm)
    for kind, title, maximum, left in [
        (0, "Training cross entropy", 8, 75),
        (1, "Validation MRR", 0.08, 540),
    ]:
        label(left, 100, title)
        for i in range(5):
            y = 330 - 50 * i
            line(f"{left},{y} {left + 342},{y}", "#dde5ea", 1)
            label(left - 48, y + 5, f"{maximum * i / 4:g}")
        for arm in arms:
            curves = [r["curve"] for r in runs if r["arm"] == arm]
            values = [sum(v[kind] for v in epoch) / 3 for epoch in zip(*curves, strict=True)]
            line(
                " ".join(
                    f"{left + 18 * i},{330 - v * 200 / maximum:.2f}" for i, v in enumerate(values)
                ),
                colors[arm],
            )
        label(left, 353, "1")
        label(left + 150, 353, "Epoch")
        label(left + 330, 353, "20")
    label(
        25,
        406,
        "Exploratory test MRR   /   460 withheld origins   /   95% query bootstrap intervals",
    )
    for i, (name, row) in enumerate(results.items()):
        y = 440 + i * 35
        label(25, y + 5, name)
        v = row["MRR"]
        lo, hi = row["ci"]["MRR"]
        line(f"150,{y} {150 + 9000 * v},{y}", colors.get(name, "#87a2b1"), 13)
        line(f"{150 + 9000 * lo},{y} {150 + 9000 * hi},{y}", "#101820")
        label(852, y + 5, f"{v:.5f}")
    label(150, 763, "0")
    label(690, 763, "0.06")
    (DOC / "comparison.svg").write_text(
        "\n".join(svg + ["</g></svg>"]) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
