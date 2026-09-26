"""Rebuild the development figure from saved numeric results."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

RESULTS = Path(__file__).resolve().parent / "results"


def main():
    lp = json.loads((RESULTS / "liquidity.json").read_text())["daily_usd"]
    ink, teal, copper, gray = "#162E42", "#006E70", "#AB490D", "#607485"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": ink,
                         "ytick.color": ink, "xtick.color": ink, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.spines.left": False, "axes.edgecolor": "#CAD3D7"})
    fig, a = plt.subplots(figsize=(7.6, 5.3))
    fig.subplots_adjust(left=.12, right=.96, bottom=.23, top=.75)
    a.tick_params(length=0, pad=7)
    a.grid(axis="y", lw=.7, color="#E2E7EB")
    a.set_axisbelow(True)
    a.axhline(0, color=gray, lw=.9)
    a.text(0, 1.32, "Can selective pauses cut losses?", transform=a.transAxes, fontsize=14, fontweight="bold")
    a.text(0, 1.21, "Net flow markout, USD per day   /   80% minimum participation", transform=a.transAxes, fontsize=10, color=gray)
    days = np.arange(len(lp))
    for i, (key, label, color) in enumerate([("always_in", "Always in", gray),
                                            ("quota_calendar", "Calendar", copper),
                                            ("quota_ridge", "Ridge", teal)]):
        a.bar(days + (i - 1) * .24, [r[key]["net"] for r in lp.values()], .22,
              color=color, label=label, zorder=2)
    a.set_ylim(-1120, 100)
    a.set_xticks(days, [f"Sep {s[-2:]}" for s in lp])
    a.set_yticks(np.arange(-1000, 1, 250))
    a.legend(frameon=False, ncol=3, loc="lower left", bbox_to_anchor=(-.025, 1.00), handlelength=1.2)
    a.set_xlabel("September 2026  ·  $1 million starting position", labelpad=12)
    fig.text(.12, .045, "Development replay only.", color=gray, fontsize=10)
    fig.savefig(RESULTS / "comparison.png", dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    main()
