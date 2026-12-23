"""How big a gap can each benchmark detect?

Reads ``benchmarks.csv`` (benchmark list with verified test-set sizes and source URLs) and the
leaderboard audit's ``adjacent_pairs.csv``, then computes with ``osel.stats.min_detectable_difference``
the smallest accuracy gap the two-sided exact McNemar test detects with 80% power at alpha 0.05:

* at assumed disagreement rates of 10%, 15% and 25%, for every verified benchmark;
* at the observed median disagreement rate between adjacent-ranked models, where the audit has
  per-question data for that benchmark.

Observed disagreement for one adjacent pair is (flips_for + flips_against) / n_questions from
``adjacent_pairs.csv``, i.e. the share of the audit's common questions on which exactly one of the two
models passes. The benchmark's value is the median over all of its adjacent pairs. That rate is then
applied to the benchmark's official test-set size.

Usage::

    python build_table.py [--jobs N]

Writes ``results/benchmark_power.csv`` and ``docs/benchmark-power.md`` (paths relative to the repo).
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from osel.stats import mcnemar_power, min_detectable_difference

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BENCHMARKS = HERE / "benchmarks.csv"
AUDIT_PAIRS = REPO / "research" / "leaderboard-audit" / "results" / "adjacent_pairs.csv"
OUT_CSV = HERE / "results" / "benchmark_power.csv"
OUT_DOC = REPO / "docs" / "benchmark-power.md"

RATES = (0.10, 0.15, 0.25)
POWER = 0.8
ALPHA = 0.05
HEADLINE_GAP = 0.03
HEADLINE_RATE = 0.15
CATEGORY_ORDER = [
    "Knowledge & reasoning",
    "Math",
    "Code",
    "Agents & software engineering",
    "Safety",
    "Multimodal",
]


def mdd(args: tuple[int, float]) -> float:
    n, rate = args
    return min_detectable_difference(n, rate, power=POWER, alpha=ALPHA)


def observed_disagreement(path: Path) -> dict[str, tuple[float, int, float]]:
    """Per audit benchmark: median adjacent-pair disagreement rate, pair count, median adjacent gap (pts)."""
    rates: dict[str, list[float]] = defaultdict(list)
    gaps: dict[str, list[float]] = defaultdict(list)
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            d = int(row["flips_for"]) + int(row["flips_against"])
            rates[row["benchmark"]].append(d / int(row["n_questions"]))
            gaps[row["benchmark"]].append(float(row["gap_pts"]))
    return {b: (statistics.median(r), len(r), statistics.median(gaps[b])) for b, r in rates.items()}


def pts(x: float | None) -> str:
    """Gap as accuracy points for the docs table."""
    if x is None:
        return ""
    if math.isinf(x):
        return "n/d"
    return f"{100 * x:.1f}"


def csv_val(x: float | None) -> str:
    if x is None:
        return ""
    return "inf" if math.isinf(x) else f"{100 * x:.2f}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jobs", type=int, default=None, help="worker processes (default: CPU count)")
    args = ap.parse_args()

    with BENCHMARKS.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    verified = [r for r in rows if r["status"] == "verified"]
    skipped = [r for r in rows if r["status"] != "verified"]
    observed = observed_disagreement(AUDIT_PAIRS)
    for r in verified:
        key = r["audit_key"]
        if key and key not in observed:
            raise SystemExit(f"audit key {key!r} for {r['benchmark']} not in {AUDIT_PAIRS.name}")

    tasks: list[tuple[int, float]] = []
    for r in verified:
        n = int(r["n"])
        tasks += [(n, rate) for rate in RATES]
        if r["audit_key"]:
            tasks.append((n, observed[r["audit_key"]][0]))
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = dict(zip(tasks, pool.map(mdd, tasks), strict=True))

    table = []
    for r in verified:
        n = int(r["n"])
        gaps = {rate: results[(n, rate)] for rate in RATES}
        # For n/d cells, the best case: every disagreement goes one way (gap = rate).
        maxpow = {rate: mcnemar_power(n, rate, rate, ALPHA) for rate in RATES if math.isinf(gaps[rate])}
        rec = dict(r, n=n, gaps=gaps, nd_maxpow=maxpow)
        if r["audit_key"]:
            rate, pairs, med_gap = observed[r["audit_key"]]
            obs_gap = results[(n, rate)]
            rec.update(
                obs_rate=rate,
                obs_pairs=pairs,
                obs_gap=obs_gap,
                med_adj_gap=med_gap,
                adj_below=med_gap < 100 * obs_gap,
            )
        else:
            rec.update(obs_rate=None, obs_pairs=None, obs_gap=None, med_adj_gap=None, adj_below=None)
        table.append(rec)
    table.sort(key=lambda t: (CATEGORY_ORDER.index(t["category"]), -t["n"], t["benchmark"]))

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            [
                "benchmark",
                "category",
                "task_type",
                "n",
                "split_counted",
                "source_url",
                "mdd_pts_at_10pct",
                "mdd_pts_at_15pct",
                "mdd_pts_at_25pct",
                "audit_key",
                "audit_adjacent_pairs",
                "observed_median_disagreement",
                "mdd_pts_at_observed",
                "median_adjacent_gap_pts",
                "median_adjacent_gap_below_detectable",
            ]
        )
        for t in table:
            w.writerow(
                [
                    t["benchmark"],
                    t["category"],
                    t["task_type"],
                    t["n"],
                    t["split_counted"],
                    t["source_url"],
                    *(csv_val(t["gaps"][rate]) for rate in RATES),
                    t["audit_key"],
                    t["obs_pairs"] or "",
                    "" if t["obs_rate"] is None else f"{t['obs_rate']:.4f}",
                    csv_val(t["obs_gap"]),
                    "" if t["med_adj_gap"] is None else f"{t['med_adj_gap']:.2f}",
                    "" if t["adj_below"] is None else t["adj_below"],
                ]
            )

    OUT_DOC.write_text(render(table, skipped), encoding="utf-8", newline="\n")
    print(f"{len(table)} benchmarks verified, {len(skipped)} skipped; wrote {OUT_CSV} and {OUT_DOC}")


def render(table: list[dict], skipped: list[dict]) -> str:
    total = len(table)
    g15 = [t["gaps"][HEADLINE_RATE] for t in table]
    miss3 = sum(g > HEADLINE_GAP for g in g15)
    miss3_10 = sum(t["gaps"][0.10] > HEADLINE_GAP for t in table)
    miss5 = sum(g > 0.05 for g in g15)
    nd = sum(math.isinf(g) for g in g15)
    under1 = sum(g <= 0.01 for g in g15)
    finite = [g for g in g15 if not math.isinf(g)]
    median15 = statistics.median(finite + [math.inf] * nd)
    audited = [t for t in table if t["obs_rate"] is not None]
    obs_rates = [t["obs_rate"] for t in audited]
    obs_miss3 = sum(t["obs_gap"] > HEADLINE_GAP for t in audited)
    below = sum(t["adj_below"] for t in audited)
    edges = [
        (t["benchmark"], rate, p) for t in table for rate, p in t["nd_maxpow"].items() if p >= POWER - 0.01
    ]

    L = [
        "# How big a gap can each benchmark detect?",
        "",
        "When two models are scored on the same questions, a benchmark can only separate them if the "
        "accuracy gap is large compared with its noise. This page lists, for "
        f"{total} widely used AI benchmarks, the **smallest accuracy gap that the benchmark detects "
        "reliably**: with 80% probability (power), using the two-sided exact McNemar test at alpha 0.05, "
        "the paired test that `osel compare` reports.",
        "",
        "## Headline",
        "",
        f"- At a 15% disagreement rate, **{miss3} of {total} benchmarks cannot reliably detect a "
        f"3-point accuracy gap** (their minimum detectable gap is above 3 points). At 10% disagreement it is "
        f"{miss3_10} of {total}.",
        f"- {miss5} of {total} cannot reliably detect a 5-point gap at 15% disagreement"
        + (f", and {nd} cannot detect any gap at all at that rate (marked n/d)." if nd else "."),
        f"- Only {under1} of {total} resolve a 1-point gap at 15% disagreement. The median minimum "
        f"detectable gap is {pts(median15)} points.",
    ]
    if audited:
        L.append(
            f"- On the {len(audited)} benchmarks with per-question leaderboard data, adjacent-ranked models "
            f"disagree on a median of {100 * min(obs_rates):.0f}% to {100 * max(obs_rates):.0f}% of "
            f"questions. At those observed rates, {obs_miss3} of {len(audited)} cannot reliably detect a "
            "3-point gap."
        )
        L.append(
            f"- **On {below} of {len(audited)} of those benchmarks, the median gap between neighbouring "
            "leaderboard ranks is smaller than the smallest gap the benchmark can detect** at its observed "
            "disagreement rate (per-benchmark comparison in the table below)."
        )
    L += [
        "",
        "## The model",
        "",
        "Two models A and B answer the same n questions. The disagreement rate d is held fixed, and the "
        "accuracy gap is P(A right, B wrong) minus P(A wrong, B right), so the gap can never exceed d; "
        "when even a gap of d (every disagreement going the same way) does not reach 80% power, the table "
        "shows n/d.",
        "",
        "## How to read the table",
        "",
        "- **n** is the number of test questions (or tasks), verified from the official paper, dataset "
        "card or repository linked in the Source column.",
        "- **Disagreement rate** is the share of questions where one model passes and the other fails. "
        "Only those questions carry information about which model is better, so the detectable gap depends "
        "on it as much as on n. Similar models disagree less; very different models disagree more.",
        "- **Gap at 10% / 15% / 25%** is the minimum detectable accuracy gap, in percentage points, if the "
        "two models disagree on that share of questions. A true gap smaller than this is missed more than "
        "20% of the time.",
        "- **n/d** (not detectable): even if every disagreement went the same way, the test would not "
        "reach 80% power. The benchmark is too small for that disagreement rate."
        + "".join(
            f" {b} at {100 * rate:.0f}% is a knife edge: its best-case power is {pw:.3f}, just under 0.8."
            for b, rate, pw in edges
        ),
        "",
        "Every number is computed by `osel.stats.min_detectable_difference` "
        "([`osel power`](power.md)); none is approximated.",
        "",
    ]
    for cat in CATEGORY_ORDER:
        rows = [t for t in table if t["category"] == cat]
        if not rows:
            continue
        L += [
            f"## {cat}",
            "",
            "| Benchmark | Task | n | Gap at 10% | Gap at 15% | Gap at 25% | Source |",
            "|---|---|---:|---:|---:|---:|---|",
        ]
        for t in rows:
            g = t["gaps"]
            L.append(
                f"| {t['benchmark']} | {t['task_type']} | {t['n']:,} | {pts(g[0.10])} | {pts(g[0.15])} | "
                f"{pts(g[0.25])} | [{t['split_counted']}]({t['source_url']}) |"
            )
        L.append("")

    L += [
        "## Observed disagreement between adjacent-ranked models",
        "",
        "For benchmarks covered by the [leaderboard audit](https://github.com/orridian/osel/tree/main/"
        "research/leaderboard-audit), the disagreement rate does not have to be assumed. For each pair of "
        "models ranked next to each other, the rate is the share of the audit's common questions on which "
        "exactly one of the two passed, (flips for + flips against) / questions, from "
        "`results/adjacent_pairs.csv`. The table reports the median over all adjacent pairs and the minimum "
        "detectable gap at that rate with the official test-set size. It also reports the median accuracy "
        "gap between those adjacent pairs (on the audit's question set), and whether that typical "
        "one-rank gap is smaller than the detectable gap.",
        "",
        "| Benchmark | n | Adjacent pairs | Median disagreement | Gap at observed rate "
        "| Median adjacent gap | Adjacent gap below detectable? |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for t in audited:
        L.append(
            f"| {t['benchmark']} | {t['n']:,} | {t['obs_pairs']} | {100 * t['obs_rate']:.1f}% | "
            f"{pts(t['obs_gap'])} | {t['med_adj_gap']:.2f} | {'yes' if t['adj_below'] else 'no'} |"
        )
    L += [
        "",
        "Data: per-question pass/fail results from the [eval-arena](https://github.com/all-the-noises/"
        "eval-arena) project (Wang, arXiv 2512.21326), release `data-12-25-25`, filtered as in the audit "
        "(pass/fail models only, questions every kept model answered). The audit's question set can be a "
        "subset of the official one; only the rate is carried over. CRUXEval-O has just two models in that "
        "data, so its rate comes from a single pair.",
        "",
        "## Caveats",
        "",
        "- **Contamination is a separate issue.** Test-set contamination changes what an accuracy score "
        "means, but not this power calculation, which depends only on n and the disagreement rate.",
        "- **Questions are treated as independent.** Benchmarks with clustered items (several questions "
        "from one passage, repository or subject) carry less information than their size suggests, so the "
        "real minimum detectable gap is larger.",
        "- **One run per model.** The test covers question sampling only. Run-to-run variation from "
        "sampling temperature, agent non-determinism or flaky tests adds noise on top, so again the real "
        "detectable gap is larger. Averaging several runs per question reduces this.",
        "- **Disagreement varies by model pair.** Closely related models (two checkpoints of one model) "
        "disagree on fewer questions than models from different families, and the median rates above are "
        "medians over many pairs. Measure it for your own pair with `osel power --from-runs a.json b.json`.",
        "- **Pass/fail scoring is assumed.** Benchmarks scored with F1, graded rubrics or partial credit "
        "(noted in `benchmarks.csv`) are shown as if each item were 0/1.",
        "- **Full test sets are assumed** (MGSM is per language). Reports that use a subset, such as a "
        "single WMDP domain, have fewer questions and a larger detectable gap.",
        "- 80% power and alpha 0.05 are conventions. Higher power or a multiple-comparison correction "
        "makes every gap larger.",
        "",
    ]
    if skipped:
        L += [
            "## Skipped",
            "",
            "These benchmarks were considered but not included, because their test-set size could not be "
            "verified from an official source:",
            "",
        ]
        for s in skipped:
            L.append(f"- [{s['benchmark']}]({s['source_url']}): {s['note']}")
        L.append("")
    L += [
        "## Reproduce",
        "",
        "```console",
        "$ python research/power-table/build_table.py",
        "```",
        "",
        "The benchmark list, sizes and sources are in `research/power-table/benchmarks.csv`; results are "
        "written to `research/power-table/results/benchmark_power.csv` and to this page.",
        "",
    ]
    return "\n".join(L)


if __name__ == "__main__":
    main()
