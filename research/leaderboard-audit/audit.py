"""Leaderboard audit: are adjacent leaderboard rankings statistically resolved?

Input: eval-arena per-question results (github.com/all-the-noises/eval-arena,
release data-12-25-25), one JSON line per (benchmark, model, example) with pass1.
For every benchmark, models are ranked by accuracy on the examples that all of
them answered. Each adjacent pair is compared with osel's exact paired method
(Newcombe interval + exact McNemar) and with the paired percentile bootstrap.

Usage: python audit.py DATA_DIR OUT_DIR
"""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

from osel import stats

ALPHA = 0.05
N_RESAMPLES = 2000


def bootstrap_resolved(n: int, b: int, c: int, seed: int = 0) -> bool:
    """Paired percentile bootstrap of the mean difference, sampled from its exact law.

    Resampling n paired 0/1 differences is a multinomial draw of how many land on
    -1 (b cells), +1 (c cells) and 0, so drawing those counts directly gives the
    same bootstrap distribution as resampling rows, in O(1) per resample.
    """
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not cryptography
    means = []
    for _ in range(N_RESAMPLES):
        nb = rng.binomialvariate(n, b / n) if b else 0
        rest = n - nb
        pc = c / (n - b) if n > b else 0.0
        nc = rng.binomialvariate(rest, pc) if c and rest else 0
        means.append((nc - nb) / n)
    means.sort()
    lo = stats.quantile(means, 0.025)
    hi = stats.quantile(means, 0.975)
    return lo > 0 or hi < 0


def load(path: Path) -> dict[str, dict[str, float]]:
    table: dict[str, dict[str, float]] = defaultdict(dict)
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            table[r["model"]][str(r["example_id"])] = float(r["pass1"])
    return table


def audit_benchmark(name: str, table: dict[str, dict[str, float]]) -> list[dict]:
    # Keep binary models only; use examples every kept model answered.
    models = {m: s for m, s in table.items() if s and stats.is_binary(list(s.values()))}
    if len(models) < 2:
        return []
    common = set.intersection(*(set(s) for s in models.values()))
    if len(common) < 10:
        return []
    ids = sorted(common)
    acc = {m: sum(s[i] for i in ids) / len(ids) for m, s in models.items()}
    ranked = sorted(acc, key=lambda m: (-acc[m], m))
    rows = []
    for rank, (hi, lo) in enumerate(zip(ranked, ranked[1:], strict=False), start=1):
        base = [models[lo][i] for i in ids]
        cur = [models[hi][i] for i in ids]
        ex = stats.paired_binary(base, cur)
        rows.append(
            {
                "benchmark": name,
                "n_questions": len(ids),
                "n_models": len(ranked),
                "rank": rank,
                "higher": hi,
                "lower": lo,
                "acc_higher": round(acc[hi], 4),
                "acc_lower": round(acc[lo], 4),
                "gap_pts": round(100 * (acc[hi] - acc[lo]), 2),
                "flips_for": ex.discordant_c,
                "flips_against": ex.discordant_b,
                "mcnemar_p": ex.mcnemar_p,
                "exact_low": round(ex.interval.low, 4),
                "exact_high": round(ex.interval.high, 4),
                "exact_resolved": ex.mcnemar_p < ALPHA and ex.interval.excludes_zero(),
                "bootstrap_resolved": bootstrap_resolved(len(ids), ex.discordant_b, ex.discordant_c),
            }
        )
    return rows


def main(data_dir: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict] = []
    for path in sorted(Path(data_dir).glob("*.jsonl")):
        all_rows += audit_benchmark(path.stem, load(path))
    with (out / "adjacent_pairs.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(all_rows[0]))
        w.writeheader()
        w.writerows(all_rows)
    by: dict[str, list[dict]] = defaultdict(list)
    for r in all_rows:
        by[r["benchmark"]].append(r)
    summary = []
    for b, rs in by.items():
        top = rs[0]
        summary.append(
            {
                "benchmark": b,
                "n_questions": rs[0]["n_questions"],
                "n_models": rs[0]["n_models"],
                "adjacent_pairs": len(rs),
                "unresolved_exact": sum(not r["exact_resolved"] for r in rs),
                "bootstrap_only": sum(r["bootstrap_resolved"] and not r["exact_resolved"] for r in rs),
                "top1_gap_pts": top["gap_pts"],
                "top1_p": round(top["mcnemar_p"], 4),
                "top1_resolved": top["exact_resolved"],
            }
        )
    with (out / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    tot = len(all_rows)
    un = sum(not r["exact_resolved"] for r in all_rows)
    bo = sum(r["bootstrap_resolved"] and not r["exact_resolved"] for r in all_rows)
    t1 = sum(not s["top1_resolved"] for s in summary)
    print(
        f"benchmarks={len(summary)} adjacent_pairs={tot} unresolved={un} ({un / tot:.1%})"
        f" bootstrap_only={bo} top1_unresolved={t1}/{len(summary)}"
    )


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
