"""Compare repeated runs: k baseline runs against k current runs on the same examples.

Each example's score is averaged over its runs on each side, then the per-example
differences are compared with the paired bootstrap. With at least two runs on each
side, the variance of the mean difference is also split into

* **prediction noise**: run-to-run variation (sampling, temperature, nondeterminism),
  estimated from the within-example variance across runs (denominator k - 1), and
* **data noise**: variation from which examples are in the eval set,

following Wang, *Measuring all the noises of LLM Evals* (arXiv 2512.21326):
``Var(mean diff) = (sigma2_data + sigma2_pred_b / k_b + sigma2_pred_c / k_c) / n``.
Averaging more runs shrinks only the prediction part, so a large prediction share means
more runs will tighten the interval, and a large data share means more examples will.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass, field
from typing import Any

from osel import stats
from osel.compare import _require_finite_scores, compatibility_issues
from osel.errors import IncompatibleRunsError, InvalidInputError
from osel.record import RunRecord


@dataclass
class RepeatedMetric:
    metric: str
    higher_is_better: bool
    k_baseline: int
    k_current: int
    n: int
    baseline_mean: float | None
    current_mean: float | None
    mean_diff: float | None
    ci_low: float | None = None
    ci_high: float | None = None
    ci_excludes_zero: bool | None = None
    se_total: float | None = None
    se_prediction: float | None = None
    se_data: float | None = None


@dataclass
class RepeatedComparison:
    baseline_runs: list[str]
    current_runs: list[str]
    confidence: float
    metrics: list[RepeatedMetric]
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _check_side(label: str, runs: list[RunRecord], reference: RunRecord) -> None:
    for run in runs:
        _require_finite_scores(label, run)
        issues = compatibility_issues(reference, run)
        if issues:
            raise IncompatibleRunsError(f"{label} run {run.run_id} is not comparable", issues)


def _per_example(runs: list[RunRecord], metric: str, ids: list[str]) -> tuple[list[float], list[float]]:
    """Mean and within-example sample variance (k - 1 denominator) across runs."""
    by_run = [r.scores_by_id(metric) for r in runs]
    means, variances = [], []
    for i in ids:
        vals = [s[i] for s in by_run]
        means.append(math.fsum(vals) / len(vals))
        variances.append(statistics.variance(vals) if len(vals) > 1 else 0.0)
    return means, variances


def compare_repeated(
    baselines: list[RunRecord],
    currents: list[RunRecord],
    *,
    confidence: float | None = None,
    n_resamples: int | None = None,
    seed: int | None = None,
) -> RepeatedComparison:
    """Compare repeated runs. All runs must be mutually comparable (same dataset and metrics)."""
    if not baselines or not currents:
        raise InvalidInputError("compare_repeated needs at least one baseline and one current run")
    reference = baselines[0]
    _check_side("baseline", baselines, reference)
    _check_side("current", currents, reference)

    last = currents[0]
    conf = confidence or float(last.statistics.get("confidence", 0.95))
    samples = n_resamples or int(last.statistics.get("bootstrap_samples", 1000))
    base_seed = seed if seed is not None else int(last.statistics.get("seed", 0))
    k_b, k_c = len(baselines), len(currents)

    all_runs = baselines + currents
    shared = [m for m in reference.metrics if all(m in r.metrics for r in all_runs)]
    results: list[RepeatedMetric] = []
    warnings: list[str] = []
    for idx, name in enumerate(shared):
        ids = sorted(set.intersection(*(set(r.scores_by_id(name)) for r in all_runs)))
        b_mean, b_var = _per_example(baselines, name, ids)
        c_mean, c_var = _per_example(currents, name, ids)
        n = len(ids)
        rm = RepeatedMetric(
            metric=name,
            higher_is_better=bool(reference.metrics[name].get("higher_is_better", True)),
            k_baseline=k_b,
            k_current=k_c,
            n=n,
            baseline_mean=math.fsum(b_mean) / n if n else None,
            current_mean=math.fsum(c_mean) / n if n else None,
            mean_diff=None,
        )
        if n:
            paired = stats.paired_difference(
                b_mean, c_mean, confidence=conf, n_resamples=samples, seed=base_seed + idx
            )
            assert paired is not None
            rm.mean_diff = paired.mean_diff
            if paired.interval is not None and n > 1:
                rm.ci_low, rm.ci_high = paired.interval.low, paired.interval.high
                rm.ci_excludes_zero = paired.interval.excludes_zero()
        if n > 1:
            diffs = [c - b for b, c in zip(b_mean, c_mean, strict=True)]
            var_total = statistics.variance(diffs) / n
            rm.se_total = math.sqrt(var_total)
            if k_b > 1 and k_c > 1:
                var_pred = (math.fsum(b_var) / n / k_b + math.fsum(c_var) / n / k_c) / n
                rm.se_prediction = math.sqrt(var_pred)
                rm.se_data = math.sqrt(max(var_total - var_pred, 0.0))
        results.append(rm)

    for rm in results:
        dropped = len({i for r in all_runs for i in r.scores_by_id(rm.metric)}) - rm.n
        if dropped:
            warnings.append(
                f"metric {rm.metric!r}: {dropped} example(s) were not scored in every run and are left "
                f"out; compared on the {rm.n} scored in all of them"
            )
    if k_b < 2 or k_c < 2:
        warnings.append(
            "run-to-run (prediction) noise needs at least 2 runs on each side; "
            "only the total is reported"
        )
    return RepeatedComparison(
        baseline_runs=[r.run_id for r in baselines],
        current_runs=[r.run_id for r in currents],
        confidence=conf,
        metrics=results,
        warnings=warnings,
    )


def render_repeated(cmp: RepeatedComparison) -> str:
    def f(x: float | None) -> str:
        return "n/a" if x is None else f"{x:+.4f}"

    def g(x: float | None) -> str:
        return "n/a" if x is None else f"{x:.4f}"

    kb, kc = len(cmp.baseline_runs), len(cmp.current_runs)
    pct = round(cmp.confidence * 100)
    lines = [f"Repeated comparison: {kb} baseline runs vs {kc} current runs"]
    for m in cmp.metrics:
        lines.append("")
        lines.append(f"{m.metric}  (n={m.n} examples)")
        lines.append(f"  baseline mean {g(m.baseline_mean)}   current mean {g(m.current_mean)}")
        ci = "n/a" if m.ci_low is None else f"[{m.ci_low:+.4f}, {m.ci_high:+.4f}]"
        lines.append(f"  difference {f(m.mean_diff)}   {pct}% CI {ci}")
        lines.append(
            f"  standard error {g(m.se_total)}; estimated parts: prediction {g(m.se_prediction)}"
            f" (run-to-run), data {g(m.se_data)} (which examples)"
        )
    for w in cmp.warnings:
        lines.append(f"\nWARNING: {w}")
    return "\n".join(lines)
