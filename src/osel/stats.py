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
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from statistics import NormalDist
from typing import TypeVar

SMALL_SAMPLE = 30

T = TypeVar("T")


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
    b ~ Binomial(b + c, 0.5); the p-value doubles the smaller tail. Returns 1.0 when there
    are no discordant pairs.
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


# --- power of the exact McNemar test ----------------------------------------------------------
#
# Model: each of n paired questions is discordant (the two systems disagree) with probability
# p_disc. Given D discordant pairs, b (pairs the second system wins) ~ Binomial(D, q) with
# q = (1 + delta / p_disc) / 2, so the expected accuracy difference (b - c) / n is delta.
# The exact two-sided McNemar test rejects when min(b, c) <= k_D, the largest k whose
# p-value min(1, 2 P(Bin(D, 1/2) <= k)) is <= alpha (k_D = -1 if none). Power is
#   sum_D P(D) * [P(b <= k_D) + P(b >= D - k_D)].
# Both sums run over windows of +-12 standard deviations around the mode (plus a margin); the
# omitted mass is negligible (far below 1e-20), so results are exact to floating-point accuracy.

_WINDOW_SD = 12.0


_THRESHOLDS: dict[tuple[int, Fraction], int] = {}


def _threshold_cached(d: int, alpha: Fraction) -> int:
    """Largest k with exact two-sided McNemar p-value(k, d - k) <= alpha; -1 if none."""
    key = (d, alpha)
    hit = _THRESHOLDS.get(key)
    if hit is not None:
        return hit
    # reject at k iff 2 * sum_{i<=k} C(d, i) <= alpha * 2^d  (integer arithmetic, exact)
    limit = alpha.numerator * (1 << d)
    den = alpha.denominator
    k, term, tail = -1, 1, 0
    while k + 1 <= d // 2:
        nxt = tail + term
        if 2 * nxt * den > limit:
            break
        k += 1
        tail = nxt
        term = term * (d - k) // (k + 1)
    _THRESHOLDS[key] = k
    return k


def _binom_window(n: int, p: float) -> tuple[int, list[float]]:
    """(lo, pmf[lo..hi]) for Binomial(n, p) over a window holding all but ~1e-30 of the mass."""
    if p <= 0.0:
        return 0, [1.0]
    if p >= 1.0:
        return n, [1.0]
    mode = min(n, int((n + 1) * p))
    sd = math.sqrt(n * p * (1 - p))
    w = int(_WINDOW_SD * sd) + 30
    lo, hi = max(0, mode - w), min(n, mode + w)
    log_mode = (
        math.lgamma(n + 1) - math.lgamma(mode + 1) - math.lgamma(n - mode + 1)
        + mode * math.log(p) + (n - mode) * math.log1p(-p)
    )
    pm = math.exp(log_mode)
    r = p / (1 - p)
    vals = [0.0] * (hi - lo + 1)
    vals[mode - lo] = pm
    v = pm
    for k in range(mode, hi):  # pmf(k+1) = pmf(k) * (n-k)/(k+1) * r
        v = v * (n - k) / (k + 1) * r
        vals[k + 1 - lo] = v
    v = pm
    for k in range(mode, lo, -1):  # pmf(k-1) = pmf(k) * k/(n-k+1) / r
        v = v * k / (n - k + 1) / r
        vals[k - 1 - lo] = v
    return lo, vals


def _check_power_args(n: int, p_discordant: float, delta: float, alpha: float) -> None:
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("n must be a positive integer")
    if not 0.0 < p_discordant <= 1.0:
        raise ValueError("p_discordant must be in (0, 1]")
    if not 0.0 < alpha < 1.0:
        raise ValueError("alpha must be in (0, 1)")
    if not math.isfinite(delta) or abs(delta) > p_discordant + 1e-12:
        raise ValueError(
            "|delta| cannot exceed p_discordant: a gap needs at least that many disagreements"
        )


def mcnemar_power(n: int, p_discordant: float, delta: float, alpha: float = 0.05) -> float:
    """Exact power of the two-sided exact McNemar test at level ``alpha``.

    ``n`` paired questions; each is discordant with probability ``p_discordant``; the true
    accuracy difference is ``delta`` = E[(b - c) / n]. The sign of ``delta`` does not matter.
    With ``delta = 0`` the result is the test's actual size, which is at most ``alpha``.
    """
    _check_power_args(n, p_discordant, delta, alpha)
    q = min(1.0, max(0.0, (1.0 + abs(delta) / p_discordant) / 2.0))
    a = Fraction(alpha)
    d_lo, d_pmf = _binom_window(n, p_discordant)
    total = 0.0
    for i, pd in enumerate(d_pmf):
        if pd < 1e-300:
            continue
        d = d_lo + i
        k = _threshold_cached(d, a)
        if k < 0:
            continue
        b_lo, b_pmf = _binom_window(d, q)
        b_hi = b_lo + len(b_pmf) - 1
        rej = 0.0
        # lower region b <= k, upper region b >= d - k
        for b in range(b_lo, min(k, b_hi) + 1):
            rej += b_pmf[b - b_lo]
        for b in range(max(d - k, b_lo, k + 1), b_hi + 1):
            rej += b_pmf[b - b_lo]
        total += pd * rej
    return min(1.0, max(0.0, total))


def min_detectable_difference(
    n: int, p_discordant: float, power: float = 0.8, alpha: float = 0.05, *, tol: float = 1e-5
) -> float:
    """Smallest accuracy gap |delta| the exact McNemar test detects with the given power.

    Bisection on delta in (0, p_discordant]; power is increasing in |delta|. Returns
    ``math.inf`` when even delta = p_discordant (every disagreement goes one way) falls short.
    """
    if not 0.0 < power < 1.0:
        raise ValueError("power must be in (0, 1)")
    _check_power_args(n, p_discordant, 0.0, alpha)
    hi = p_discordant
    if mcnemar_power(n, p_discordant, hi, alpha) < power:
        return math.inf
    lo = 0.0
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if mcnemar_power(n, p_discordant, mid, alpha) >= power:
            hi = mid
        else:
            lo = mid
    return hi


def questions_needed(
    delta: float, p_discordant: float, power: float = 0.8, alpha: float = 0.05,
    *, max_n: int = 10_000_000,
) -> int:
    """Number of paired questions n at which the test reaches ``power`` for ``delta``.

    Exact power is a slightly saw-toothed function of n (the test is discrete), so this
    returns a crossing point found by doubling then bisection: power(n) >= target and
    power(n - 1) < target. A smaller n may occasionally also reach the target.
    """
    if not 0.0 < power < 1.0:
        raise ValueError("power must be in (0, 1)")
    if delta == 0:
        raise ValueError("delta must be non-zero")
    _check_power_args(1, p_discordant, delta, alpha)
    hi = 8
    while mcnemar_power(hi, p_discordant, delta, alpha) < power:
        hi *= 2
        if hi > max_n:
            raise ValueError(f"more than {max_n} questions would be needed")
    lo = hi // 2 if hi > 8 else 0
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if mcnemar_power(mid, p_discordant, delta, alpha) >= power:
            hi = mid
        else:
            lo = mid
    return hi


# --- agreement between two raters (e.g. human labels vs an LLM judge) -------------------------
#
# Sources (see docs/judge-agreement.md):
# - Cohen's kappa: Cohen (1960), Educational and Psychological Measurement 20(1):37-46.
# - Weighted kappa: Cohen (1968), Psychological Bulletin 70(4):213-220; with quadratic weights it
#   equals an intraclass correlation (Fleiss & Cohen 1973, Educ. Psychol. Meas. 33(3):613-619).
# - Prevalence and bias indices, PABAK: Byrt, Bishop & Carlin (1993), J Clin Epidemiol
#   46(5):423-429. Positive/negative specific agreement: Cicchetti & Feinstein (1990),
#   J Clin Epidemiol 43(6):551-558.
# - Percentile bootstrap over items: Efron & Tibshirani (1993), An Introduction to the Bootstrap.
#   Resampling uses the same seeded draw as ``paired_difference`` (``random.Random(seed)``,
#   ``choices`` of n item indices), so a mean-difference interval matches it exactly.


def confusion_matrix(
    a: Sequence[object], b: Sequence[object], categories: Sequence[object]
) -> list[list[int]]:
    """Counts with rows = rater A's category and columns = rater B's, in ``categories`` order."""
    if len(a) != len(b):
        raise ValueError("paired sequences must have equal length")
    index = {c: i for i, c in enumerate(categories)}
    if len(index) != len(categories):
        raise ValueError("categories must be distinct")
    k = len(categories)
    m = [[0] * k for _ in range(k)]
    for x, y in zip(a, b, strict=True):
        try:
            m[index[x]][index[y]] += 1
        except KeyError as exc:
            raise ValueError(f"label {exc.args[0]!r} is not in categories") from None
    return m


def _kappa_from_matrix(m: Sequence[Sequence[int]], weights: Sequence[Sequence[float]]) -> float | None:
    """1 - sum(w * observed) / sum(w * expected-by-chance); None when the denominator is 0."""
    k = len(m)
    n = sum(sum(row) for row in m)
    if n == 0:
        return None
    rows = [sum(row) for row in m]
    cols = [sum(m[i][j] for i in range(k)) for j in range(k)]
    observed = math.fsum(weights[i][j] * m[i][j] for i in range(k) for j in range(k)) / n
    expected = math.fsum(
        weights[i][j] * rows[i] * cols[j] for i in range(k) for j in range(k)
    ) / (n * n)
    if expected <= 0.0:
        return None
    return 1.0 - observed / expected


def kappa_weights(categories: Sequence[object], weights: str | None = None) -> list[list[float]]:
    """Disagreement weights: ``None`` = 0 on the diagonal, 1 elsewhere (Cohen's kappa);
    ``"quadratic"`` = (v_i - v_j)**2 using the numeric category values (Cohen 1968).

    Using the values rather than positions means a scale point nobody used (say 3 on a 1-5
    scale) still counts as lying between its neighbours.
    """
    k = len(categories)
    if weights is None:
        return [[0.0 if i == j else 1.0 for j in range(k)] for i in range(k)]
    if weights != "quadratic":
        raise ValueError("weights must be None or 'quadratic'")
    values: list[float] = []
    for c in categories:
        if isinstance(c, bool) or not isinstance(c, (int, float)):
            raise ValueError("quadratic weights need numeric categories")
        values.append(float(c))
    return [[(values[i] - values[j]) ** 2 for j in range(k)] for i in range(k)]


def cohen_kappa(
    a: Sequence[object],
    b: Sequence[object],
    *,
    categories: Sequence[object] | None = None,
    weights: str | None = None,
) -> float | None:
    """Cohen's kappa (or quadratic-weighted kappa) for two raters labelling the same items.

    ``(p_o - p_e) / (1 - p_e)``, where ``p_o`` is the observed agreement and ``p_e`` the
    agreement expected if the raters labelled independently with their own marginal rates.
    Returns None when kappa is undefined (no items, or ``p_e == 1``: both raters used a single,
    identical category throughout).
    """
    cats = list(categories) if categories is not None else sorted_categories(list(a) + list(b))
    return _kappa_from_matrix(confusion_matrix(a, b, cats), kappa_weights(cats, weights))


def sorted_categories(labels: Sequence[T]) -> list[T]:
    """Distinct labels, sorted (by ``repr`` if they are not mutually comparable)."""
    unique = list(dict.fromkeys(labels))
    try:
        return sorted(unique)  # type: ignore[type-var]
    except TypeError:
        return sorted(unique, key=repr)


def pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Pearson correlation; None if n < 2 or either side is constant."""
    if len(x) != len(y):
        raise ValueError("paired sequences must have equal length")
    n = len(x)
    if n < 2:
        return None
    mx, my = math.fsum(x) / n, math.fsum(y) / n
    dx = [v - mx for v in x]
    dy = [v - my for v in y]
    sxx = math.fsum(d * d for d in dx)
    syy = math.fsum(d * d for d in dy)
    if sxx <= 0.0 or syy <= 0.0:
        return None
    r = math.fsum(p * q for p, q in zip(dx, dy, strict=True)) / math.sqrt(sxx * syy)
    return max(-1.0, min(1.0, r))


def average_ranks(values: Sequence[float]) -> list[float]:
    """Ranks 1..n, ties given the average of the ranks they span."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for t in range(i, j + 1):
            ranks[order[t]] = avg
        i = j + 1
    return ranks


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Spearman rank correlation (Pearson correlation of average ranks); None if undefined."""
    if len(x) != len(y):
        raise ValueError("paired sequences must have equal length")
    return pearson(average_ranks(x), average_ranks(y))


@dataclass(frozen=True)
class BootstrapCI:
    interval: Interval | None
    n_resamples: int
    n_undefined: int  # resamples on which the statistic was undefined (excluded)


def paired_bootstrap_ci(
    a: Sequence[T],
    b: Sequence[T],
    statistic: Callable[[list[T], list[T]], float | None],
    *,
    confidence: float = 0.95,
    n_resamples: int = 1000,
    seed: int = 0,
) -> BootstrapCI:
    """Percentile bootstrap CI of ``statistic(a_sample, b_sample)``, resampling items (pairs).

    ``statistic`` returns a float or None (undefined on that resample, e.g. kappa when a
    resample contains a single category). Undefined resamples are excluded and counted;
    the interval is None if every resample is undefined or there are no items.
    """
    if len(a) != len(b):
        raise ValueError("paired sequences must have equal length")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be in (0, 1)")
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")
    n = len(a)
    if n == 0:
        return BootstrapCI(None, n_resamples, n_resamples)
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not cryptography
    idx = range(n)
    values: list[float] = []
    for _ in range(n_resamples):
        pick = rng.choices(idx, k=n)
        v = statistic([a[i] for i in pick], [b[i] for i in pick])
        if v is not None and math.isfinite(v):
            values.append(float(v))
    undefined = n_resamples - len(values)
    if not values:
        return BootstrapCI(None, n_resamples, undefined)
    values.sort()
    alpha = (1 - confidence) / 2
    iv = Interval(quantile(values, alpha), quantile(values, 1 - alpha), confidence)
    return BootstrapCI(iv, n_resamples, undefined)


@dataclass(frozen=True)
class TwoByTwo:
    """Binary agreement summaries for a 2x2 table (``pos`` = the positive category).

    ``both_pos`` (a), ``a_only`` (b: A positive, B negative), ``b_only`` (c), ``both_neg`` (d).
    """

    both_pos: int
    a_only: int
    b_only: int
    both_neg: int

    @property
    def n(self) -> int:
        return self.both_pos + self.a_only + self.b_only + self.both_neg

    def prevalence_index(self) -> float:
        """(a - d) / n (Byrt et al. 1993): far from 0 when one category dominates."""
        return (self.both_pos - self.both_neg) / self.n

    def bias_index(self) -> float:
        """(b - c) / n (Byrt et al. 1993): far from 0 when the raters' positive rates differ."""
        return (self.a_only - self.b_only) / self.n

    def pabak(self) -> float:
        """Prevalence- and bias-adjusted kappa, 2 * p_o - 1 (Byrt et al. 1993)."""
        return 2 * (self.both_pos + self.both_neg) / self.n - 1

    def positive_agreement(self) -> float | None:
        """2a / (2a + b + c) (Cicchetti & Feinstein 1990); None if no positives at all."""
        den = 2 * self.both_pos + self.a_only + self.b_only
        return 2 * self.both_pos / den if den else None

    def negative_agreement(self) -> float | None:
        """2d / (2d + b + c) (Cicchetti & Feinstein 1990); None if no negatives at all."""
        den = 2 * self.both_neg + self.a_only + self.b_only
        return 2 * self.both_neg / den if den else None


def two_by_two(a: Sequence[object], b: Sequence[object], positive: object) -> TwoByTwo:
    """Collapse paired labels into a 2x2 table: ``positive`` vs everything else."""
    if len(a) != len(b):
        raise ValueError("paired sequences must have equal length")
    if not a:
        raise ValueError("need at least one pair")
    pp = pn = np_ = nn = 0
    for x, y in zip(a, b, strict=True):
        if x == positive and y == positive:
            pp += 1
        elif x == positive:
            pn += 1
        elif y == positive:
            np_ += 1
        else:
            nn += 1
    return TwoByTwo(pp, pn, np_, nn)
