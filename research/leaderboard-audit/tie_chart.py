"""Chart: which SWE-bench Verified systems are statistically tied with #1 (exact paired test).

Usage: python tie_chart.py DATA_DIR OUT_PNG [TOP_K]
"""

from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from osel import stats  # noqa: E402

TIED, BELOW = "#257de0", "#f47230"  # default palette slots 1-2 (validated)
TEXT, TEXT2 = "#191919", "#666666"


def main(data_dir: str, out: str, top_k: int = 25) -> None:
    table: dict[str, dict[str, float]] = defaultdict(dict)
    for line in (Path(data_dir) / "swebench-verified.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        table[r["model"]][str(r["example_id"])] = float(r["pass1"])
    models = {m: s for m, s in table.items() if stats.is_binary(list(s.values()))}
    ids = sorted(set.intersection(*(set(s) for s in models.values())))
    acc = {m: sum(s[i] for i in ids) / len(ids) for m, s in models.items()}
    ranked = sorted(acc, key=lambda m: (-acc[m], m))[:top_k]
    top = ranked[0]
    tied = {}
    for m in ranked[1:]:
        ex = stats.paired_binary([models[m][i] for i in ids], [models[top][i] for i in ids])
        tied[m] = not (ex.mcnemar_p < 0.05 and ex.interval.excludes_zero())
    tied[top] = True
    n_tied = sum(tied[m] for m in ranked[1:])

    def label(m: str) -> str:
        return re.sub(r"^\d{8}_", "", m)[:38]

    fig, ax = plt.subplots(figsize=(8, 8.6), dpi=200)
    ys = list(range(len(ranked)))[::-1]
    for y, m in zip(ys, ranked, strict=True):
        ax.plot(acc[m] * 100, y, "o", ms=8, color=TIED if tied[m] else BELOW,
                markeredgecolor="white", markeredgewidth=2)
        ax.text(acc[m] * 100 + 0.35, y, f"{acc[m] * 100:.1f}", va="center", fontsize=8, color=TEXT2)
    ax.set_yticks(ys, [f"#{i + 1}  {label(m)}" for i, m in enumerate(ranked)], fontsize=8, color=TEXT)
    lo = min(acc[m] for m in ranked) * 100
    ax.set_xlim(lo - 6, acc[top] * 100 + 3)
    ax.set_xlabel(f"% resolved on {len(ids)} SWE-bench Verified tasks", color=TEXT2, fontsize=9)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#cccccc")
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", colors=TEXT2, labelsize=8)
    ax.xaxis.grid(True, color="#eeeeee")
    ax.set_axisbelow(True)
    k = 1 + max(i for i, m in enumerate(ranked) if tied[m])
    fig.suptitle(f"SWE-bench Verified: #1 is statistically tied with #2 through #{k}",
                 x=0.02, ha="left", fontsize=13, color=TEXT, fontweight="bold")
    fig.text(0.02, 0.945, f"#1 vs each of the top {len(ranked)}: exact paired test (McNemar + Newcombe "
             "interval), 5% level", fontsize=8.5, color=TEXT2)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=TIED, label="not distinguishable from #1"),
                       Patch(color=BELOW, label="significantly below #1")],
              loc="lower right", frameon=False, fontsize=8)
    fig.text(0.02, 0.01, "Data: eval-arena (Wang, arXiv 2512.21326), release data-12-25-25. "
             "One run per system. Code: github.com/orridian/osel", fontsize=7, color=TEXT2)
    fig.tight_layout(rect=(0, 0.02, 1, 0.94))
    fig.savefig(out, facecolor="white")
    print(f"tied={n_tied}/{len(ranked) - 1} n={len(ids)} models={len(models)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 25)
