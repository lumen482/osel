# osel_paired.py — paired significance for eval comparisons (reference implementation)
# From OSEL https://github.com/orridian/osel (MIT). Copy freely; keep this header so others can find updates.
#
# One file, Python >= 3.9, standard library only. Drop it into your repository instead of adding
# a dependency. It reproduces the numbers `osel compare --paired-method auto` reports:
#
#   compare_paired(a, b)       pass/fail scores of two systems on the same items -> accuracies,
#                              difference b - a, Newcombe interval, discordant counts, exact
#                              McNemar p-value
#   paired_bootstrap(a, b)     continuous per-item scores -> seeded percentile-bootstrap interval
#                              of the mean difference b - a (same RNG stream as osel)
#   mcnemar_exact, newcombe_paired_interval, wilson, holm, mcnemar_power,
#   min_detectable_difference  the building blocks
#
# Methods: Newcombe (1998) method 10 for the paired difference; Wilson (1927) score interval;
# exact two-sided McNemar test (doubled smaller binomial tail); Holm (1979) step-down adjustment.
#
# MIT License. Copyright (c) 2026 The OSEL contributors. Permission is hereby granted, free of
# charge, to any person obtaining a copy of this software and associated documentation files
# (the "Software"), to deal in the Software without restriction, including without limitation
# the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
# the Software, and to permit persons to whom the Software is furnished to do so, subject to the
# following conditions: The above copyright notice and this permission notice shall be included
# in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS",
# WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES
# OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
# ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE
# OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""Paired significance for comparing two systems on the same eval items.

Example::

    from osel_paired import compare_paired
    r = compare_paired({"q1": 1, "q2": 0, "q3": 1}, {"q1": 1, "q2": 1, "q3": 1})
    print(r.diff, r.low, r.high, r.p)
"""

from __future__ import annotations

import math
import random
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from statistics import NormalDist
from typing import Any

VERSION = "1.0.0"

__all__ = [
    "VERSION",
    "BootstrapResult",
    "PairedResult",
    "align",
    "compare_paired",
    "holm",
    "mcnemar_exact",
    "mcnemar_power",
    "min_detectable_difference",
    "newcombe_paired_interval",
    "paired_bootstrap",
    "wilson",
]


# --- alignment ---------------------------------------------------------------------------------


def _sorted_ids(ids: Any) -> list[Any]:
    try:
        return sorted(ids)
    except TypeError:  # mixed id types: any fixed order will do
        return sorted(ids, key=repr)


def align(
    a: Mapping[Hashable, float], b: Mapping[Hashable, float], *, allow_partial: bool = False
) -> tuple[list[Any], list[float], list[float]]:
    """Pair two ``{item_id: score}`` mappings by id; return ``(ids, a_scores, b_scores)``.

    Ids are sorted (osel's order). By default every id must appear in both mappings: a pairing
    that silently drops items is how a comparison ends up on a different test set. With
    ``allow_partial=True`` only the shared ids are used, but some must be shared.
    """
    only_a = set(a) - set(b)
    only_b = set(b) - set(a)
    shared = set(a) & set(b)
    if (only_a or only_b) and not allow_partial:
        raise ValueError(
            f"item ids differ: {len(only_a)} only in a (e.g. {_sorted_ids(only_a)[:3]}), "
            f"{len(only_b)} only in b (e.g. {_sorted_ids(only_b)[:3]}); "
            "score both systems on the same items, or pass allow_partial=True"
        )
    if not shared and (a or b):
        raise ValueError("no item ids in common: these are not paired results")
    ids = _sorted_ids(shared)
    return ids, [a[k] for k in ids], [b[k] for k in ids]


# --- exact pass/fail statistics ----------------------------------------------------------------


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value from the discordant counts ``b`` and ``c``.

    Under "no difference" b ~ Binomial(b + c, 1/2); the p-value doubles the smaller tail.
    Returns 1.0 when there are no discordant pairs.
    """
    if b < 0 or c < 0:
        raise ValueError("discordant counts must be non-negative")
    m = b + c
    if m == 0:
        return 1.0
    tail = sum(math.comb(m, i) for i in range(min(b, c) + 1))
    return min(1.0, float(Fraction(2 * tail, 2**m)))


def wilson(k: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Wilson score interval ``(low, high)`` for a proportion ``k / n`` (n >= 1)."""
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
    return low, high


def newcombe_paired_interval(
    both: int, b: int, c: int, neither: int, confidence: float = 0.95
) -> tuple[float, float]:
    """Newcombe (1998) method 10 interval ``(low, high)`` for p_second - p_first, paired 0/1.

    Cells: ``both`` = right in both; ``b`` = first right, second wrong; ``c`` = first wrong,
    second right; ``neither`` = wrong in both.
    """
    n = both + b + c + neither
    if n < 1 or min(both, b, c, neither) < 0:
        raise ValueError("cell counts must be non-negative with a positive total")
    p2, p1 = (both + c) / n, (both + b) / n
    l1, u1 = wilson(both + c, n, confidence)
    l2, u2 = wilson(both + b, n, confidence)
    # Correlation between the two margins, with Newcombe's continuity adjustment.
    num: float = both * neither - c * b
    if num > 0:
        num = max(num - n / 2, 0.0)
    den = math.sqrt((both + c) * (b + neither) * (both + b) * (c + neither))
    phi = num / den if den > 0 else 0.0
    theta = p2 - p1
    dl = (p2 - l1) ** 2 - 2 * phi * (p2 - l1) * (u2 - p1) + (u2 - p1) ** 2
    du = (u1 - p2) ** 2 - 2 * phi * (u1 - p2) * (p1 - l2) + (p1 - l2) ** 2
    low = max(-1.0, theta - math.sqrt(max(dl, 0.0)))
    high = min(1.0, theta + math.sqrt(max(du, 0.0)))
    return low, high


@dataclass(frozen=True)
class PairedResult:
    """Pass/fail comparison of system ``b`` against system ``a`` on the same ``n`` items."""

    n: int
    acc_a: float
    acc_b: float
    diff: float  # acc_b - acc_a
    low: float  # Newcombe interval for diff
    high: float
    confidence: float
    b: int  # discordant: a right, b wrong
    c: int  # discordant: a wrong, b right
    p: float  # exact two-sided McNemar p-value

    def excludes_zero(self) -> bool:
        return self.low > 0 or self.high < 0


def _as_binary(x: Any, side: str, item: Any) -> int:
    if isinstance(x, bool) or x in (0, 1):
        return int(x)
    raise ValueError(f"score for item {item!r} in {side} is {x!r}; pass/fail scores must be 0 or 1")


def compare_paired(
    a: Mapping[Hashable, float],
    b: Mapping[Hashable, float],
    *,
    confidence: float = 0.95,
    allow_partial: bool = False,
) -> PairedResult:
    """Compare pass/fail (0/1) scores of system ``b`` against system ``a``, keyed by item id.

    Same numbers as ``osel compare --paired-method auto`` with ``a`` as baseline and ``b`` as
    current. Raises ``ValueError`` on mismatched ids (see :func:`align`), non-0/1 scores, or no
    items.
    """
    ids, xs, ys = align(a, b, allow_partial=allow_partial)
    if not ids:
        raise ValueError("no items to compare")
    both = nb = nc = neither = 0
    for k, x, y in zip(ids, xs, ys):  # noqa: B905 - align() returns equal lengths
        x, y = _as_binary(x, "a", k), _as_binary(y, "b", k)
        if x and y:
            both += 1
        elif x:
            nb += 1
        elif y:
            nc += 1
        else:
            neither += 1
    n = len(ids)
    low, high = newcombe_paired_interval(both, nb, nc, neither, confidence)
    return PairedResult(
        n=n,
        acc_a=(both + nb) / n,
        acc_b=(both + nc) / n,
        diff=(nc - nb) / n,
        low=low,
        high=high,
        confidence=confidence,
        b=nb,
        c=nc,
        p=mcnemar_exact(nb, nc),
    )


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, returned in the input order."""
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted = [0.0] * len(pvalues)
    running_max = 0.0
    for rank, i in enumerate(order):
        running_max = max(running_max, (len(pvalues) - rank) * pvalues[i])
        adjusted[i] = min(1.0, running_max)
    return adjusted


# --- continuous scores: seeded paired bootstrap ------------------------------------------------


def _quantile(sorted_values: Sequence[float], q: float) -> float:
    pos = (len(sorted_values) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    if lo == hi:
        return float(sorted_values[lo])
    return float(sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo))


@dataclass(frozen=True)
class BootstrapResult:
    n: int
    mean_diff: float  # mean of (b - a)
    low: float  # percentile bootstrap interval for mean_diff
    high: float
    confidence: float

    def excludes_zero(self) -> bool:
        return self.low > 0 or self.high < 0


def paired_bootstrap(
    a: Mapping[Hashable, float],
    b: Mapping[Hashable, float],
    *,
    confidence: float = 0.95,
    n_resamples: int = 1000,
    seed: int = 0,
    allow_partial: bool = False,
) -> BootstrapResult:
    """Percentile-bootstrap interval for the mean per-item difference ``b - a``.

    Matches osel bit for bit: ids sorted, differences resampled with
    ``random.Random(seed).choices``, means by ``math.fsum``, linear-interpolation quantiles.
    (``osel compare`` seeds metric number ``i`` with ``seed + i``.) Unreliable below ~30 items.
    """
    ids, xs, ys = align(a, b, allow_partial=allow_partial)
    if not ids:
        raise ValueError("no items to compare")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be in (0, 1)")
    if n_resamples < 1:
        raise ValueError("n_resamples must be >= 1")
    bad = [i for i, x, y in zip(ids, xs, ys) if not (math.isfinite(x) and math.isfinite(y))]  # noqa: B905
    if bad:
        raise ValueError(f"non-finite score for id(s) {bad[:5]!r}; drop or fix them first")
    diffs = [y - x for x, y in zip(xs, ys)]  # noqa: B905 - align() returns equal lengths
    n = len(diffs)
    m = math.fsum(diffs) / n
    if all(d == diffs[0] for d in diffs):  # no variation to resample
        return BootstrapResult(n, m, float(diffs[0]), float(diffs[0]), confidence)
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not cryptography
    means = sorted(math.fsum(rng.choices(diffs, k=n)) / n for _ in range(n_resamples))
    alpha = (1 - confidence) / 2
    return BootstrapResult(n, m, _quantile(means, alpha), _quantile(means, 1 - alpha), confidence)


# --- power of the exact McNemar test -----------------------------------------------------------
#
# Each of n paired items is discordant with probability p_disc. Given D discordant pairs, the
# number won by the better system ~ Binomial(D, q), q = (1 + delta / p_disc) / 2, so the expected
# accuracy gap is delta. Power = sum_D P(D) * P(reject | D), summed over +-12 sd windows.

_WINDOW_SD = 12.0
_THRESHOLDS: dict[tuple[int, Fraction], int] = {}


def _threshold(d: int, alpha: Fraction) -> int:
    """Largest k with exact McNemar p-value(k, d - k) <= alpha; -1 if none."""
    key = (d, alpha)
    hit = _THRESHOLDS.get(key)
    if hit is not None:
        return hit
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
    for k in range(mode, hi):
        v = v * (n - k) / (k + 1) * r
        vals[k + 1 - lo] = v
    v = pm
    for k in range(mode, lo, -1):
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
    """Exact power of the two-sided exact McNemar test for a true accuracy gap ``delta``.

    ``n`` items, each discordant with probability ``p_discordant``. Sign of ``delta`` is
    ignored; ``delta = 0`` gives the test's actual size (at most ``alpha``).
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
        k = _threshold(d, a)
        if k < 0:
            continue
        b_lo, b_pmf = _binom_window(d, q)
        b_hi = b_lo + len(b_pmf) - 1
        rej = 0.0
        for b in range(b_lo, min(k, b_hi) + 1):
            rej += b_pmf[b - b_lo]
        for b in range(max(d - k, b_lo, k + 1), b_hi + 1):
            rej += b_pmf[b - b_lo]
        total += pd * rej
    return min(1.0, max(0.0, total))


def min_detectable_difference(
    n: int, p_discordant: float, power: float = 0.8, alpha: float = 0.05, *, tol: float = 1e-5
) -> float:
    """Smallest gap ``|delta|`` detected with the given power; ``math.inf`` if none is."""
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
