"""Which models are statistically tied with each benchmark's #1?

For each benchmark in the eval-arena data, use the same filtering as ``audit.py`` (pass/fail models
only, questions every kept model answered), rank by accuracy, then compare #1 with every other
model using osel's exact paired method. A model counts as *tied with #1* when that comparison is
not resolved (McNemar p >= 0.05 or the Newcombe interval includes 0), the same rule ``audit.py``
uses for adjacent pairs.

"Tied" means the published per-question data cannot separate the two models at the 5% level; it
does not mean they are equally good. Each comparison is a separate test against #1 with no
multiple-comparison correction, so the tied group is, if anything, slightly too small.

Usage::

    python tied_groups.py DATA_DIR RESULTS_DIR [DOCS_PAGE]

Writes ``RESULTS_DIR/tied_with_top.csv`` and, if given, a Markdown page.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from audit import load

from osel import stats


def tied_with_top(name: str, table: dict[str, dict[str, float]]) -> list[dict]:
    models = {m: s for m, s in table.items() if s and stats.is_binary(list(s.values()))}
    if len(models) < 2:
        return []
    common = set.intersection(*(set(s) for s in models.values()))
    if len(common) < 10:
        return []
    ids = sorted(common)
    acc = {m: sum(s[i] for i in ids) / len(ids) for m, s in models.items()}
    ranked = sorted(acc, key=lambda m: (-acc[m], m))
    top = ranked[0]
    rows = []
    for rank, m in enumerate(ranked, start=1):
        if m == top:
            p, low, high, tied = 1.0, 0.0, 0.0, True
        else:
            ex = stats.paired_binary([models[m][i] for i in ids], [models[top][i] for i in ids])
            p, low, high = ex.mcnemar_p, ex.interval.low, ex.interval.high
            tied = not (p < 0.05 and ex.interval.excludes_zero())
        rows.append({
            "benchmark": name, "n_questions": len(ids), "n_models": len(ranked), "rank": rank,
            "model": m, "accuracy": round(acc[m], 4), "gap_to_top_pts": round((acc[top] - acc[m]) * 100, 2),
            "p_vs_top": round(p, 6), "diff_low": round(low, 4), "diff_high": round(high, 4),
            "tied_with_top": tied,
        })
    return rows


def render_page(rows: list[dict]) -> str:
    by: dict[str, list[dict]] = {}
    for r in rows:
        by.setdefault(r["benchmark"], []).append(r)
    summary = []
    for b, rs in by.items():
        tied = [r for r in rs if r["tied_with_top"]]
        summary.append((b, rs, tied))
    summary.sort(key=lambda t: (-len(t[2]), t[0]))
    n_multi = sum(1 for _, _, t in summary if len(t) > 1)
    out = [
        "# Leaderboard ties: who is statistically tied with #1?",
        "",
        "For each public benchmark below, the #1 model was compared question by question with every "
        "other model, using osel's exact paired test (McNemar plus Newcombe's paired interval). "
        "A model is **tied with #1** when the published per-question results cannot separate the two "
        "at the 5% level.",
        "",
        f"On **{n_multi} of {len(summary)}** benchmarks, #1 is statistically tied with at least one "
        "other model.",
        "",
        "Tied does not mean equally good. It means this data cannot tell which is better. Each "
        "model is tested separately against #1 without a multiple-comparison correction, so the tied "
        "groups are, if anything, slightly too small.",
        "",
        "Data: per-question pass/fail results from the "
        "[eval-arena](https://github.com/all-the-noises/eval-arena) project "
        "(Wang, arXiv 2512.21326), release `data-12-25-25`, filtered as in the "
        "[leaderboard audit](https://github.com/orridian/osel/tree/main/research/leaderboard-audit): "
        "pass/fail models only, questions every model answered. Reproduce with "
        "`research/leaderboard-audit/tied_groups.py`.",
        "",
        "| Benchmark | Questions | Models | #1 (accuracy) | Tied with #1 |",
        "|---|---:|---:|---|---:|",
    ]
    for b, rs, tied in summary:
        top = rs[0]
        out.append(
            f"| {b} | {top['n_questions']} | {top['n_models']} | "
            f"{top['model']} ({top['accuracy'] * 100:.1f}%) | {len(tied) - 1} |"
        )
    out += ["", "## Tied groups", ""]
    for b, _rs, tied in summary:
        if len(tied) < 2:
            continue
        out.append(f"### {b}")
        out.append("")
        out.append("| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |")
        out.append("|---:|---|---:|---:|---:|")
        for r in tied:
            p = "—" if r["rank"] == 1 else f"{r['p_vs_top']:.3g}"
            out.append(
                f"| {r['rank']} | {r['model']} | {r['accuracy'] * 100:.1f}% | "
                f"{r['gap_to_top_pts']:.2f} | {p} |"
            )
        out.append("")
    return "\n".join(out) + "\n"


def main(data_dir: str, out_dir: str, page: str | None = None) -> None:
    rows: list[dict] = []
    for path in sorted(Path(data_dir).glob("*.jsonl")):
        rows += tied_with_top(path.stem, load(path))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "tied_with_top.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    if page:
        Path(page).write_text(render_page(rows), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:4])
