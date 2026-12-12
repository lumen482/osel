# Spec: exact paired test and score interval for binary metrics

Status: implemented on branch feat/exact-paired-binary (2026-12-11). Note: Newcombe values are checked by property tests and the coverage simulation; a match against the paper's Table II is still TODO for the reviewer. Target release: 0.1.0a3. Not yet implemented.
Owner: maintainer. Independent statistical review requested before the default changes.

## 1. Problem

`osel compare` and `osel check --require-ci` decide using a percentile bootstrap interval on
per-example differences (`stats.paired_difference` → `stats.bootstrap_mean_ci`).

For pass/fail metrics on small eval sets, that interval is too narrow:

- Our own simulation (operations/acceleration/statistics/) measured 0.605 coverage at n=10 with
  a +5 point effect, against a nominal 0.95.
- Bowyer, Aitchison & Ivanova (ICML 2025, arXiv 2503.01747) found that CLT intervals under-cover
  below a few hundred items.
- evalstats (Arawjo, arXiv 2609.35815) warns against bootstrap intervals at small N.
- Kotawala (arXiv 2605.30315) recommends McNemar-style tests for binary accuracy and the
  bootstrap for graded metrics.

Users who rely on `--require-ci` can get a "real regression" verdict that is noise. This is the
most common OSEL case: accuracy and exact-match metrics on 20–200 examples.

## 2. Scope

In scope:
- Metrics whose per-example scores in **both** runs are all in {0, 1} ("binary metrics"). This
  is detected from the data, not declared.

Out of scope (separate specs if users ask):
- Graded metrics (they keep the bootstrap)
- Clustered items
- Repeated predictions
- Power analysis
- Multiple-comparison correction changes

## 3. Method

For aligned pairs, count the discordant pairs:
- `b` = baseline 1, current 0
- `c` = baseline 0, current 1

With n pairs, the difference is `d = (c - b) / n`.

1. **Exact McNemar p-value (two-sided):** `p = min(1, 2 * BinomCDF(min(b, c); b + c, 0.5))`.
   p = 1 when b + c = 0. Pure Python, using `math.comb`; for b + c > 1000, use log-space sums.
2. **Interval for d:** Newcombe's hybrid score interval for paired proportions (Newcombe 1998,
   "Improved confidence intervals for the difference between binomial proportions based on
   paired data", Stat. Med. 17:2635–2650, method 10).
   - It is built from Wilson intervals for the two marginal proportions, with the phi
     correlation correction.
   - It is closed form, deterministic (no seed), and well studied for small n.
   - When the phi denominator is 0, use phi = 0 (Newcombe's convention).
3. **Decision:** `ci_excludes_zero` uses the score interval. The p-value is reported alongside
   and is consistent with it in typical cases. If they disagree, report both and add a warning;
   never pick silently.

No new runtime dependency: PyYAML stays the only one. scipy/statsmodels may be used **only in
tests** (dev extra) to produce reference values.

## 4. Semantics and compatibility (no silent change)

- New setting `statistics.paired_method`: `"bootstrap"` (current behavior) | `"auto"`.
  - CLI: `--paired-method {bootstrap,auto}`.
  - SDK: `evaluate(..., paired_method=)` and `compare_runs(..., paired_method=)`.
  - `auto` uses the exact method for binary metrics and the bootstrap otherwise.
- **0.1.0a3 default stays `bootstrap`.** When a metric is binary and the method is bootstrap,
  `compare` prints a hint recommending `--paired-method auto`.
- Proposed default switch to `auto` in 0.1.0a4. It needs: a CHANGELOG "Changed" entry, a docs
  note, the independent reviewer's sign-off (or an explicit note that review hasn't happened),
  and one release of warning.
- Run-record and comparison JSON gain **optional** fields, so schema v1 stays valid:
  - `MetricComparison.paired_method` (`"bootstrap"` | `"exact-binary"`)
  - `mcnemar_p`, `discordant_b`, `discordant_c`
  - `schemas/run-record-v1.schema.json` is updated with these as optional; old records still
    validate.
- The existing `_uninformative_ci_reason` rule does not apply to the exact method. Its warning
  text says why: "exact method: CI computed from b=…, c=…".
- The small-sample warning text is updated for the exact method. Small n still gives wide
  intervals, and we say so rather than suppressing the warning.

## 5. Files

| File | Change |
|---|---|
| `src/osel/stats.py` | `mcnemar_exact(b, c) -> float`, `wilson(k, n, conf)`, `newcombe_paired_interval(a, b, c, d, conf) -> Interval`, `is_binary(values)`, `paired_binary(baseline, current, conf) -> PairedDifference` (adds b, c, p) |
| `src/osel/compare.py` | select the method per metric; new fields on `MetricComparison`; warnings |
| `src/osel/cli.py` | `--paired-method` on `compare` and `check` |
| `src/osel/report.py` | show method, b/c and p in Markdown/HTML reports |
| `src/osel/__init__.py` / SDK | pass the parameter through |
| `schemas/run-record-v1.schema.json` | optional fields |
| `docs/statistics.md`, `docs/known-limitations.md`, `docs/tutorial-paired-ci.md`, `docs/cli.md` | explain both methods and when each applies |
| `CHANGELOG.md` | Added (a3); Changed (a4, if adopted) |

## 6. Acceptance criteria

1. **Reference values:** for ≥ 12 fixed (a, b, c, d) tables, including b + c = 0, b = 0, c = 0,
   n = 1, n = 5, n = 10, and n = 1000, `mcnemar_exact` matches
   `statsmodels.stats.contingency_tables.mcnemar(exact=True)` to 1e-12. The interval matches
   published Newcombe worked examples (the paper's Table II) to 4 decimals.
2. **Coverage simulation** (test marked `slow`, run in CI nightly or manually):
   - For n ∈ {10, 20, 50, 100, 200}, marginal p ∈ {0.5, 0.8, 0.95}, effect ∈ {0, 0.05, 0.10},
     and correlation ∈ {0.3, 0.7}, with 2,000 simulated datasets each.
   - Mean coverage of the exact interval must be ≥ 0.93 in every cell with n ≥ 20, and reported
     honestly for n = 10.
   - Results are written to `operations/acceleration/statistics/coverage-exact.md`, next to the
     bootstrap numbers.
3. **Type-I rate:** under effect 0, the `check --require-ci --paired-method auto` false-
   regression rate is ≤ 0.05 + Monte Carlo error at every n.
4. **Compatibility:**
   - All existing tests pass unchanged with the default `bootstrap`.
   - Old run records load, compare and validate against the schema.
   - Existing comparison fields are unchanged with `bootstrap`; four optional keys are added (`paired_method`, `discordant_b`, `discordant_c`, `mcnemar_p`) plus a pass/fail hint warning.
5. **Mixed metrics:** one binary and one graded metric in the same comparison each get the right
   method, and the report labels both.
6. **Determinism:** the exact method gives identical results regardless of `seed`.
7. **Docs:** mkdocs `--strict` passes. `statistics.md` states the assumption (pairs are
   independent across examples), cites Newcombe 1998 and McNemar 1947, and says the method was
   not independently reviewed (until review happens).
8. **Gates:** ruff, mypy strict, and the full test suite are green on 3.10–3.13 × Linux/macOS/
   Windows.

## 7. Risks

- **Misdetected "binary":** a graded metric whose sample happens to be all 0/1. Mitigation:
  allow a metric to declare `binary: true|false` to override detection later; for now, report
  the detected method so users can see it.
- **Score interval and McNemar can disagree near the boundary.** Handled by reporting both
  (§3.3).
- **Changing the default changes verdicts in users' CI.** That's why it's opt-in for a3, with
  the switch announced for a4.
- **We aren't statisticians:** request review on the GitHub issue from the researchers already
  contacted (Bowyer, Kotawala, Dror). Do not claim validation.

## 8. Contributor fit

Good bounded task for a repeat contributor:
- Part A: `stats.py` functions plus reference tests
- Part B: wiring and CLI
- Part C: coverage simulation and docs

File it as one tracking issue with three sub-issues; the maintainer reviews the statistics.
