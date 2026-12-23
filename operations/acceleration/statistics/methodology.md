# OSEL statistical methodology (as implemented)

Status: describes the code on branch `acceleration-2026-12` (`src/osel/stats.py`, `src/osel/compare.py`, `src/osel/metrics.py`, `src/osel/record.py`). It has **not** been independently reviewed. See [review-checklist.md](review-checklist.md).

## 1. Per-run statistics

For each metric, over **scored examples only** (failed examples are counted in `n_errors`, not scored as 0):

| Quantity | Implementation |
|---|---|
| Point estimate | `math.fsum(values) / n` |
| Spread | sample SD, `n - 1` denominator; `None` for n < 2 |
| CI | percentile bootstrap of the mean (`bootstrap_mean_ci`) |
| Small-sample flag | `n < 30` (`stats.SMALL_SAMPLE`) |

Scores come from `metrics.check_score`: booleans become 0.0/1.0, non-numbers raise, **non-finite values (NaN, ±inf) raise `MetricError`**.

## 2. Bootstrap algorithm (`stats.bootstrap_mean_ci`)

1. n = 0: return `None`. Validate `0 < confidence < 1` and `n_resamples >= 1` (else `ValueError`).
2. If every value equals the first (includes n = 1): return the zero-width interval `[v, v]` without resampling.
3. `rng = random.Random(seed)` (Mersenne Twister). For each of `B = n_resamples` resamples: `rng.choices(values, k=n)` (with replacement, uniform), mean via `fsum / n`.
4. Sort the B means; with `alpha = (1 - confidence) / 2` return `quantile(means, alpha)` and `quantile(means, 1 - alpha)`, using linear interpolation between order statistics (`pos = (B - 1) * q`; same as NumPy default / `statistics.quantiles(method="inclusive")`).

This is the plain **percentile** bootstrap: no bias correction, no acceleration (not BCa), no studentization.

**Resampling unit:** the individual example (one score, or one per-example difference). There is no cluster/block option.

**Defaults:** B = 1000, confidence = 0.95, seed = 0; taken from the current run's `statistics` block at compare time unless overridden.

## 3. Seeding

- One `random.Random(seed)` per interval; results are bit-reproducible for the same inputs, order, seed, B and Python `random` implementation.
- In `compare_runs`, metric *i* (in baseline metric order, restricted to shared metrics) uses `seed = base_seed + i`. Adding or reordering metrics therefore changes the seed used for a given metric.
- Point estimates never depend on the seed; only the bounds do. With discrete (0/1) metrics the resampled means lie on a 1/n grid, so bounds are often *identical* across seeds (`test_discrete_metric_bounds_can_be_seed_invariant`).

## 4. Paired vs unpaired semantics

`compare_runs` reports two different things per metric:

- **`delta`** = the mean per-example difference over the examples scored in **both** runs. When both runs scored the same examples this equals `current_mean - baseline_mean`. (Up to 0.1.0a6 it was always the difference of the two runs' own means.)
- **Paired statistics** (only for compatible runs): IDs scored in both runs, sorted; differences `d_k = current_k - baseline_k`; `paired_mean_diff = mean(d)`; CI = `bootstrap_mean_ci(d)`. `ci_excludes_zero = low > 0 or high < 0`.

There is no unpaired bootstrap of the difference in means; `delta` has no interval of its own.

`direction` (improved / degraded / unchanged) is derived from `delta` and `higher_is_better`, with `|delta| <= 1e-12` treated as unchanged.

## 5. Missing and unmatched IDs

- Only IDs present in **both** runs' `scores` for that metric are paired; others are silently dropped from the paired analysis (`paired_n` shows how many remain).
- Disjoint IDs: `paired_n = 0`, no paired fields, `ci_excludes_zero = None`; `delta` is still reported (test `test_disjoint_ids_produce_no_paired_statistics`).
- Failures in the current run are detected by `find_regressions` through the error-count rule (`current_n_errors - baseline_n_errors > max_new_errors`), not through the mean.
- Incompatible runs (dataset identity, metric version or direction differs, or no shared metrics) raise unless `allow_incompatible`, in which case **no** paired statistics are computed.

## 6. Uninformative-CI rule (`compare._uninformative_ci_reason`)

- `paired_n < 2`: note set, `ci_excludes_zero = None`.
- Interval width ≤ 1e-12 and `|mean_diff| > 1e-12` (all differences identical and non-zero): accepted only if the two-sided sign-test probability `2 * 0.5**n < 1 - confidence` (n ≥ 6 at 95%); otherwise note set and `ci_excludes_zero = None`.
- All differences zero: `[0, 0]`, `ci_excludes_zero = False`.

The rule only inspects zero-width intervals. A *nearly* degenerate interval (e.g. one discordant pair among many, or a very small `confidence`) is not flagged.

## 7. Warnings

Per comparison (`_comparison_warnings`): uninformative-interval notes; `0 < paired_n < 30` small-sample warning; and when k ≥ 2 metrics have a defined `ci_excludes_zero`, a multiplicity note with `1 - confidence**k` (independence) and `min(1, k * (1 - confidence))` (Bonferroni-style upper bound).

## 8. Multiplicity

No adjustment of intervals or decisions. `find_regressions` evaluates each metric separately; with `require_ci` the family-wise false-alarm rate across k metrics is up to `k * (1 - confidence)`. Users are told to pre-register one primary metric.

## 9. Regression gate (`find_regressions`)

A metric regresses if: missing in current; no scored examples in current; new errors exceed `max_new_errors`; or degradation (from the unpaired `delta`, sign-adjusted) exceeds tolerance + 1e-12, and, if `require_ci`, `ci_excludes_zero is True`. Note the mixed design: the magnitude test uses the unpaired delta, the noise test uses the paired CI.

## 10. Empirical coverage check (exploratory)

`coverage_sim.py` (this folder) draws i.i.d. paired Bernoulli data and calls `stats.paired_difference` as `compare` does. Run on 2026-12-09, Windows 11, Python from `.venv`, command `python operations/acceleration/statistics/coverage_sim.py` (reps=200, B=500, 95%, seed=20261209, 34.4 s):

| scenario | n=10 | n=30 | n=100 | n=300 |
|---|---|---|---|---|
| null, acc≈0.70, 20% discordant | 0.965 (12% zero-width) | 0.955 | 0.965 | 0.940 |
| +5 pt, acc≈0.70, 15% discordant | **0.605** (21% zero-width) | 0.915 | 0.940 | 0.930 |
| null, acc≈0.95, 4% discordant | 1.000* (69% zero-width) | 1.000* (32% zero-width) | 0.960 | 0.955 |

Monte Carlo SE ≈ 0.015 at 0.95 (200 reps). *Coverage of 1.000 is an artefact: most intervals are `[0, 0]` because no discordant pairs were drawn, which trivially "covers" a true difference of 0 while saying nothing.

Caveats: 200 reps is small; B = 500, not the default 1000; only three hand-picked joint distributions; i.i.d. examples (no clustering, no run-to-run variance); the compare-layer uninformative rule is not applied in the simulation (it would null some zero-width cases). Readings: at n=10 the interval can badly under-cover a real effect; from n≈30 coverage is in the low 0.90s; at n=300 estimates are slightly below nominal (0.93–0.955), consistent with the known mild under-coverage of the percentile bootstrap, but within ~1–1.5 MC SE so not conclusive.
