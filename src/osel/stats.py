"""Statistical helpers.

Methods and assumptions (also documented in docs/statistics.md):

- Point estimate: arithmetic mean of per-example scores.
- Spread: sample standard deviation (n - 1 denominator).
- Uncertainty: percentile bootstrap confidence interval for the mean, with a fixed seed so
  results are reproducible. Assumes examples are independent draws from the population of
  interest. Percentile bootstrap intervals are unreliable for small samples (n < 30) and for
  heavily skewed scores; reports flag small n.
- Paired comparison: bootstrap CI of the mean per-example difference (current - baseline) over
  examples scored in *both* runs. This accounts for example difficulty, which unpaired
  comparisons ignore.
- Exact method for binary metrics (opt-in, ``paired_method="auto"``): when every paired score
  is 0 or 1, the interval for the difference is Newcombe's hybrid score interval for paired
  proportions (Newcombe 1998, method 10) and an exact two-sided McNemar p-value is reported
  alongside. Deterministic; no resampling.
- No universal "significant" labels are produced. A CI that excludes zero is reported as such,
  with its confidence level — nothing more.

Quantiles use linear interpolation between order statistics (the same definition as
``statistics.quantiles(method="inclusive")`` and NumPy's default), which tests check.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from statistics import NormalDist

SMALL_SAMPLE = 30


def mean(values: Sequence[float]) -> float | None:
    return math.fsum(values) / len(values) if values else None


def sample_std(values: Sequence[float]) -> float | None:
    n = len(values)
    if n < 2:
        return None
    m = math.fsum(values) / n
    return math.sqrt(math.fsum((v - m) ** 2 for v in values) / (n - 1))


def quantile(sorted_values: Sequence[float], q: float) -> float:
    """Linear-interpolation quantile of already-sorted values, 0 <= q <= 1."""
    if not sorted_values:
        raise ValueError("quantile of empty sequence")
    if not 0.0 <= q <= 1.0:
        raise ValueError("q must be within [0, 1]")
    pos = (len(sorted_values) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_values[lo])
    frac = pos - lo
    return float(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac)


@dataclass(frozen=True)
class Interval:
    low: float
    high: float
    confidence: float

    def excludes_zero(self) -> bool:
        return self.low > 0 or self.high < 0


def bootstrap_mean_ci(
    values: Sequence[float], *, confidence: float = 0.95, n_resamples: int = 1000, seed: int = 0
) -> Interval | None:
    """Percentile bootstrap CI for the mean. None if there are no values."""
    n = len(values)
    if n == 0:
        return None
    if not 0 < confidence < 1:
        raise ValueError("confidence must be in (0, 1)")
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")
    if all(v == values[0] for v in values):  # includes n == 1: no variation to resample
        v = float(values[0])
        return Interval(v, v, confidence)
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not cryptography
    means = sorted(math.fsum(rng.choices(values, k=n)) / n for _ in range(n_resamples))
    alpha = (1 - confidence) / 2
    return Interval(quantile(means, alpha), quantile(means, 1 - alpha), confidence)


@dataclass(frozen=True)
class PairedDifference:
    n: int
    mean_diff: float
    interval: Interval | None


def paired_difference(
    baseline: Sequence[float],
    current: Sequence[float],
    *,
    confidence: float = 0.95,
    n_resamples: int = 1000,
    seed: int = 0,
) -> PairedDifference | None:
    """Mean and bootstrap CI of (current - baseline) over aligned pairs."""
    if len(baseline) != len(current):
        raise ValueError("paired sequences must have equal length")
    if not baseline:
        return None
    diffs = [c - b for b, c in zip(baseline, current, strict=True)]
    m = math.fsum(diffs) / len(diffs)
    ci = bootstrap_mean_ci(diffs, confidence=confidence, n_resamples=n_resamples, seed=seed)
    return PairedDifference(n=len(diffs), mean_diff=m, interval=ci)


def is_binary(values: Sequence[float]) -> bool:
    """True if every value is exactly 0 or 1 (and there is at least one)."""
    return bool(values) and all(v in (0, 1) for v in values)


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value from the discordant counts b and c.

    Under "no change" each discordant pair is equally likely to go either way, so
    min(b, c) ~ Binomial(b + c, 0.5). Returns 1.0 when there are no discordant pairs.
    """
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(math.comb(m, i) for i in range(min(b, c) + 1))
    return min(1.0, float(Fraction(2 * tail, 2**m)))


def wilson(k: int, n: int, confidence: float = 0.95) -> Interval:
    """Wilson score interval for a binomial proportion k / n (n >= 1)."""
    if n < 1 or not 0 <= k <= n:
        raise ValueError("need n >= 1 and 0 <= k <= n")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be in (0, 1)")
    z = NormalDist().inv_cdf(1 - (1 - confidence) / 2)
    z2 = z * z
    p = k / n
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    low = 0.0 if k == 0 else max(0.0, centre - half)
    high = 1.0 if k == n else min(1.0, centre + half)
    return Interval(low, high, confidence)


def newcombe_paired_interval(
    both: int, b: int, c: int, neither: int, confidence: float = 0.95
) -> Interval:
    """Newcombe (1998) method 10 interval for p_current - p_baseline on paired binary data.

    Cells: ``both`` = 1 in both runs; ``b`` = baseline 1, current 0; ``c`` = baseline 0,
    current 1; ``neither`` = 0 in both.
    """
    n = both + b + c + neither
    if n < 1 or min(both, b, c, neither) < 0:
        raise ValueError("cell counts must be non-negative with a positive total")
    p_cur, p_base = (both + c) / n, (both + b) / n
    l1, u1 = (iv := wilson(both + c, n, confidence)).low, iv.high
    l2, u2 = (iv := wilson(both + b, n, confidence)).low, iv.high
    # Correlation between the two margins, with Newcombe's continuity adjustment.
    num: float = both * neither - c * b
    if num > 0:
        num = max(num - n / 2, 0.0)
    den = math.sqrt((both + c) * (b + neither) * (both + b) * (c + neither))
    phi = num / den if den > 0 else 0.0
    theta = p_cur - p_base
    dl = (p_cur - l1) ** 2 - 2 * phi * (p_cur - l1) * (u2 - p_base) + (u2 - p_base) ** 2
    du = (u1 - p_cur) ** 2 - 2 * phi * (u1 - p_cur) * (p_base - l2) + (p_base - l2) ** 2
    low = max(-1.0, theta - math.sqrt(max(dl, 0.0)))
    high = min(1.0, theta + math.sqrt(max(du, 0.0)))
    return Interval(low, high, confidence)


@dataclass(frozen=True)
class PairedBinary:
    n: int
    mean_diff: float
    interval: Interval
    discordant_b: int  # baseline 1, current 0
    discordant_c: int  # baseline 0, current 1
    mcnemar_p: float


def paired_binary(
    baseline: Sequence[float], current: Sequence[float], *, confidence: float = 0.95
) -> PairedBinary | None:
    """Exact paired analysis for 0/1 scores. None if empty; ValueError if not binary."""
    if len(baseline) != len(current):
        raise ValueError("paired sequences must have equal length")
    if not baseline:
        return None
    if not (is_binary(baseline) and is_binary(current)):
        raise ValueError("paired_binary needs scores that are all 0 or 1")
    both = b = c = neither = 0
    for x, y in zip(baseline, current, strict=True):
        if x == 1 and y == 1:
            both += 1
        elif x == 1:
            b += 1
        elif y == 1:
            c += 1
        else:
            neither += 1
    n = len(baseline)
    return PairedBinary(
        n=n,
        mean_diff=(c - b) / n,
        interval=newcombe_paired_interval(both, b, c, neither, confidence),
        discordant_b=b,
        discordant_c=c,
        mcnemar_p=mcnemar_exact(b, c),
    )
