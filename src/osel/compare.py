"""Compare two runs and detect regressions."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from osel import stats
from osel.errors import IncompatibleRunsError, InvalidInputError
from osel.record import RunRecord

EPS = 1e-12
PAIRED_METHODS = ("bootstrap", "auto")


@dataclass
class MetricComparison:
    metric: str
    higher_is_better: bool
    baseline_mean: float | None
    current_mean: float | None
    delta: float | None
    direction: str  # improved | degraded | unchanged | unknown
    baseline_n: int = 0
    current_n: int = 0
    baseline_n_errors: int = 0
    current_n_errors: int = 0
    paired_n: int = 0
    paired_mean_diff: float | None = None
    paired_ci_low: float | None = None
    paired_ci_high: float | None = None
    ci_excludes_zero: bool | None = None
    # Why ci_excludes_zero is None although paired scores exist (interval not informative).
    ci_note: str | None = None
    # How the paired interval was computed: "bootstrap" or "exact-binary" (paired_method="auto").
    paired_method: str | None = None
    # Exact-binary only: discordant counts (baseline 1 -> current 0, baseline 0 -> current 1)
    # and the exact two-sided McNemar p-value.
    discordant_b: int | None = None
    discordant_c: int | None = None
    mcnemar_p: float | None = None
    # True when the runs did not score the same examples. ``delta`` and ``direction`` then use only
    # the examples scored in both; ``baseline_mean`` and ``current_mean`` stay each run's own mean.
    scored_sets_differ: bool = False
    paired_baseline_mean: float | None = None
    paired_current_mean: float | None = None

    def degradation(self) -> float:
        """How much worse current is than baseline (positive = worse)."""
        if self.delta is None:
            return 0.0
        return -self.delta if self.higher_is_better else self.delta


@dataclass
class Comparison:
    baseline_run: str
    current_run: str
    compatible: bool
    issues: list[str]
    metrics: list[MetricComparison]
    missing_in_current: list[str] = field(default_factory=list)
    new_in_current: list[str] = field(default_factory=list)
    confidence: float = 0.95
    warnings: list[str] = field(default_factory=list)
    paired_method: str = "bootstrap"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compatibility_issues(baseline: RunRecord, current: RunRecord) -> list[str]:
    issues: list[str] = []
    b_id, c_id = baseline.dataset.get("identity"), current.dataset.get("identity")
    if b_id != c_id:
        issues.append(f"dataset changed: baseline {b_id} vs current {c_id}")
    for name in sorted(set(baseline.metrics) & set(current.metrics)):
        bv = baseline.metrics[name].get("version")
        cv = current.metrics[name].get("version")
        if bv != cv:
            issues.append(f"metric {name!r} version changed: {bv} -> {cv}")
        if baseline.metrics[name].get("higher_is_better") != current.metrics[name].get(
            "higher_is_better"
        ):
            issues.append(f"metric {name!r} changed direction (higher_is_better)")
    if not set(baseline.metrics) & set(current.metrics):
        issues.append("runs share no metrics")
    return issues


def _direction(delta: float | None, higher_is_better: bool) -> str:
    if delta is None:
        return "unknown"
    if abs(delta) <= EPS:
        return "unchanged"
    better = delta > 0 if higher_is_better else delta < 0
    return "improved" if better else "degraded"


def _uninformative_ci_reason(paired: stats.PairedDifference, confidence: float) -> str | None:
    """Explain why a paired interval says nothing about noise, or None if it is usable.

    A bootstrap interval has zero width when there is one pair or when every per-example
    difference is identical, so it would "exclude zero" with no evidence about variability.

    - One pair: nothing can be said.
    - All differences identical and non-zero: the evidence is that every example moved the
      same way. A two-sided sign test gives probability 2 * 0.5**n of that under "no real
      change", so the result is accepted only when that is below 1 - confidence (n >= 6 at
      95%). All differences exactly zero is fine: the runs agree on every example.
    """
    if paired.n < 2:
        return f"only {paired.n} paired example: uncertainty cannot be estimated"
    iv = paired.interval
    if iv is not None and iv.high - iv.low <= EPS and abs(paired.mean_diff) > EPS:
        if 2 * 0.5**paired.n > 1 - confidence:
            return (
                f"all {paired.n} paired differences are identical and there are too few "
                "to rule out chance"
            )
    return None


def _comparison_warnings(results: list[MetricComparison], confidence: float) -> list[str]:
    out: list[str] = []
    for mc in results:
        if mc.scored_sets_differ:
            out.append(
                f"metric {mc.metric!r}: the runs did not score the same examples; compared only the "
                f"{mc.paired_n} scored in both (baseline scored {mc.baseline_n}, current {mc.current_n}). "
                "Look at the failed examples before trusting the result"
            )
        if mc.ci_note is not None:
            out.append(f"metric {mc.metric!r}: {mc.ci_note}; treat its interval as not informative")
        elif mc.paired_method == "exact-binary":
            if 0 < mc.paired_n < stats.SMALL_SAMPLE:
                out.append(
                    f"metric {mc.metric!r}: only {mc.paired_n} paired examples; the exact interval "
                    "is valid but wide, so small changes cannot be detected"
                )
        elif 0 < mc.paired_n < stats.SMALL_SAMPLE:
            out.append(
                f"metric {mc.metric!r}: only {mc.paired_n} paired examples; "
                f"bootstrap intervals are unreliable below {stats.SMALL_SAMPLE}"
            )
    k = sum(1 for mc in results if mc.ci_excludes_zero is not None)
    if k >= 2:
        chance = 1 - confidence**k
        out.append(
            f"{k} metrics compared, each at {confidence:.0%} confidence: if nothing really "
            f"changed, the chance that at least one interval excludes 0 by noise alone is about "
            f"{chance:.1%} (if metrics were independent; up to {min(1.0, k * (1 - confidence)):.1%} "
            "otherwise). Decide on one primary metric in advance."
        )
    return out


def _require_finite_scores(label: str, run: RunRecord) -> None:
    """Refuse records with NaN/inf scores (possible in hand-edited or corrupted run files).

    The runner never stores them (``check_score`` rejects them); without this check a NaN would make
    every paired statistic NaN and silently read as "CI includes 0".
    """
    bad = [
        f"{ex.get('id')!r}/{metric}"
        for ex in run.examples
        for metric, value in (ex.get("scores") or {}).items()
        if isinstance(value, (int, float)) and not math.isfinite(value)
    ]
    if bad:
        shown = ", ".join(bad[:5]) + (" ..." if len(bad) > 5 else "")
        raise InvalidInputError(f"{label} run contains non-finite scores", [shown])


def compare_runs(
    baseline: RunRecord,
    current: RunRecord,
    *,
    allow_incompatible: bool = False,
    confidence: float | None = None,
    n_resamples: int | None = None,
    seed: int | None = None,
    paired_method: str = "bootstrap",
) -> Comparison:
    """Compare two runs. Raises IncompatibleRunsError unless allow_incompatible is set.

    Paired statistics are computed only for compatible runs, over example IDs scored in both. For
    compatible runs ``delta`` and ``direction`` describe those same examples.

    ``paired_method``: ``"bootstrap"`` (default, unchanged behaviour) uses a seeded percentile
    bootstrap for every metric. ``"auto"`` uses the exact method (Newcombe score interval plus
    McNemar p-value) for metrics whose paired scores are all 0/1, and the bootstrap otherwise.
    """
    if paired_method not in PAIRED_METHODS:
        raise InvalidInputError(
            f"unknown paired method {paired_method!r}", [f"choose one of: {', '.join(PAIRED_METHODS)}"]
        )
    for label, run in (("baseline", baseline), ("current", current)):
        _require_finite_scores(label, run)
    issues = compatibility_issues(baseline, current)
    compatible = not issues
    if not compatible and not allow_incompatible:
        raise IncompatibleRunsError("runs are not comparable", issues)

    conf = confidence or float(current.statistics.get("confidence", 0.95))
    samples = n_resamples or int(current.statistics.get("bootstrap_samples", 1000))
    base_seed = seed if seed is not None else int(current.statistics.get("seed", 0))

    shared = [m for m in baseline.metrics if m in current.metrics]
    results: list[MetricComparison] = []
    hint_binary: list[str] = []
    for i, name in enumerate(shared):
        hib = bool(current.metrics[name].get("higher_is_better", True))
        b_agg = baseline.aggregates.get(name, {})
        c_agg = current.aggregates.get(name, {})
        b_mean, c_mean = b_agg.get("mean"), c_agg.get("mean")
        delta = (c_mean - b_mean) if (b_mean is not None and c_mean is not None) else None
        mc = MetricComparison(
            metric=name,
            higher_is_better=hib,
            baseline_mean=b_mean,
            current_mean=c_mean,
            delta=delta,
            direction=_direction(delta, hib),
            baseline_n=int(b_agg.get("n", 0)),
            current_n=int(c_agg.get("n", 0)),
            baseline_n_errors=int(b_agg.get("n_errors", 0)),
            current_n_errors=int(c_agg.get("n_errors", 0)),
        )
        if compatible:
            b_scores, c_scores = baseline.scores_by_id(name), current.scores_by_id(name)
            ids = sorted(set(b_scores) & set(c_scores))
            b_vals = [b_scores[k] for k in ids]
            c_vals = [c_scores[k] for k in ids]
            if ids:
                mc.paired_baseline_mean = math.fsum(b_vals) / len(ids)
                mc.paired_current_mean = math.fsum(c_vals) / len(ids)
            if set(b_scores) != set(c_scores):
                # Each run's own mean covers different examples here, so their difference can even
                # point the wrong way. Compare like with like, or say nothing.
                mc.scored_sets_differ = True
                mc.delta = (
                    math.fsum(c - b for b, c in zip(b_vals, c_vals, strict=True)) / len(ids) if ids else None
                )
                mc.direction = _direction(mc.delta, hib)
            binary = stats.is_binary(b_vals) and stats.is_binary(c_vals)
            if paired_method == "auto" and binary:
                exact = stats.paired_binary(b_vals, c_vals, confidence=conf)
                if exact is not None:
                    mc.paired_method = "exact-binary"
                    mc.paired_n = exact.n
                    mc.paired_mean_diff = exact.mean_diff
                    mc.paired_ci_low = exact.interval.low
                    mc.paired_ci_high = exact.interval.high
                    mc.ci_excludes_zero = exact.interval.excludes_zero()
                    mc.discordant_b = exact.discordant_b
                    mc.discordant_c = exact.discordant_c
                    mc.mcnemar_p = exact.mcnemar_p
                    if exact.n < 2:
                        mc.ci_note = f"only {exact.n} paired example: uncertainty cannot be estimated"
                        mc.ci_excludes_zero = None
            else:
                paired = stats.paired_difference(
                    b_vals,
                    c_vals,
                    confidence=conf,
                    n_resamples=samples,
                    seed=base_seed + i,
                )
                if paired is not None:
                    mc.paired_method = "bootstrap"
                    mc.paired_n = paired.n
                    mc.paired_mean_diff = paired.mean_diff
                    if paired.interval is not None:
                        mc.paired_ci_low = paired.interval.low
                        mc.paired_ci_high = paired.interval.high
                        mc.ci_excludes_zero = paired.interval.excludes_zero()
                    mc.ci_note = _uninformative_ci_reason(paired, conf)
                    if mc.ci_note is not None:
                        mc.ci_excludes_zero = None
                    if binary and paired.n > 0:
                        hint_binary.append(name)
        results.append(mc)

    warnings = _comparison_warnings(results, conf)
    if baseline.run_id == current.run_id:
        warnings.append(
            f"baseline and current are the same run ({baseline.run_id}); nothing was compared"
        )
    if hint_binary:
        warnings.append(
            f"metric(s) {', '.join(repr(m) for m in hint_binary)} are pass/fail (0/1); the bootstrap "
            "interval can be too narrow for small samples. Consider --paired-method auto "
            "(exact interval; see docs/statistics.md)"
        )
    return Comparison(
        paired_method=paired_method,
        warnings=warnings,
        baseline_run=baseline.run_id,
        current_run=current.run_id,
        compatible=compatible,
        issues=issues,
        metrics=results,
        missing_in_current=sorted(set(baseline.metrics) - set(current.metrics)),
        new_in_current=sorted(set(current.metrics) - set(baseline.metrics)),
        confidence=conf,
    )


@dataclass
class Regression:
    metric: str
    degradation: float
    tolerance: float
    reason: str


def _holm_adjusted(metrics: list[MetricComparison]) -> dict[str, float]:
    """Adjust all available p-values before filtering by direction or tolerance."""
    ranked = sorted((mc.mcnemar_p, mc.metric) for mc in metrics if mc.mcnemar_p is not None)
    adjusted: dict[str, float] = {}
    running_max = 0.0
    for rank, (p, name) in enumerate(ranked):
        # The step-down procedure cannot reject a hypothesis after a non-rejection.
        running_max = max(running_max, (len(ranked) - rank) * p)
        adjusted[name] = min(1.0, running_max)
    return adjusted


def find_regressions(
    comparison: Comparison,
    *,
    tolerance: float = 0.0,
    per_metric: dict[str, float] | None = None,
    require_ci: bool = False,
    p_adjust: str = "none",
    max_new_errors: int = 0,
) -> list[Regression]:
    """Return metrics that regressed.

    A metric regresses when any of these holds:

    - it is missing from the current run;
    - the current run scored no examples for it but the baseline did;
    - more examples failed (prediction or scoring errors) than in the baseline, beyond
      ``max_new_errors``. Means are computed over scored examples only, so without this
      rule a system that crashes on hard examples could *improve* its mean;
    - both runs scored examples, but none in common, so nothing could be compared;
    - its mean over the examples scored in both runs degraded by more than the allowed
      tolerance (``tolerance``, overridden per metric by ``per_metric``). With ``require_ci``
      this rule also needs the paired CI to exclude zero. With ``p_adjust="holm"`` it
      additionally needs a Holm-adjusted McNemar p-value strictly below 1 minus the
      comparison confidence.
    """
    if p_adjust not in ("none", "holm"):
        raise InvalidInputError(f"Unknown p_adjust: {p_adjust!r}")
    if p_adjust == "holm" and not require_ci:
        raise InvalidInputError("--p-adjust holm requires --require-ci")
    adjusted = _holm_adjusted(comparison.metrics) if p_adjust == "holm" else None
    limits = per_metric or {}
    out: list[Regression] = [
        Regression(m, float("inf"), limits.get(m, tolerance), "metric missing in current run")
        for m in comparison.missing_in_current
    ]
    for mc in comparison.metrics:
        allowed = limits.get(mc.metric, tolerance)
        if mc.baseline_mean is not None and mc.current_mean is None:
            out.append(
                Regression(mc.metric, float("inf"), allowed, "no examples could be scored in current run")
            )
            continue
        new_errors = mc.current_n_errors - mc.baseline_n_errors
        if new_errors > max_new_errors:
            out.append(
                Regression(
                    mc.metric,
                    float(new_errors),
                    float(max_new_errors),
                    f"{new_errors} more example(s) failed than in baseline "
                    f"({mc.baseline_n_errors} -> {mc.current_n_errors}; allowed {max_new_errors})",
                )
            )
            continue
        if mc.scored_sets_differ and mc.delta is None:
            if mc.baseline_mean is not None:
                reason = "no example was scored in both runs, so nothing could be compared"
                out.append(Regression(mc.metric, float("inf"), allowed, reason))
            continue
        deg = mc.degradation()
        if deg <= allowed + EPS:
            continue
        if require_ci and mc.ci_excludes_zero is not True:
            continue
        if adjusted is not None:
            p = adjusted.get(mc.metric)
            if p is None or 1.0 - p <= comparison.confidence:
                continue
        out.append(
            Regression(mc.metric, deg, allowed, f"mean degraded by {deg:.6g} (allowed {allowed:g})")
        )
    return out
