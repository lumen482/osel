---
title: "Which test compares two eval runs? Paired bootstrap and McNemar"
description: "How osel compares two evaluation runs: paired bootstrap for graded scores, exact McNemar and Newcombe intervals for pass/fail, and their assumptions."
---

# Comparing runs and statistics

## What osel computes

| Quantity | Method |
|---|---|
| Point estimate | Mean of per-example scores |
| Spread | Sample standard deviation (n − 1) |
| Run CI | Percentile bootstrap of the mean (default 1000 resamples, 95%, seeded) |
| Comparison delta and result | Mean per-example difference (current − baseline), over examples scored in both runs |
| Comparison CI | Paired percentile bootstrap of the mean per-example difference (current − baseline), over examples scored in both runs |

Quantiles use linear interpolation, the same definition as `statistics.quantiles(method="inclusive")` and NumPy's default. The test suite checks the implementation against the standard library (`tests/test_stats.py`).

## Assumptions and limitations

- **Independence.** Examples are treated as independent draws from the population you care about. Duplicated or near-duplicated examples make intervals too narrow.
- **Sample size.** Percentile bootstrap intervals are unreliable for small samples. osel warns below 30 scored examples.
- **Skewed or bounded scores.** For binary metrics with means near 0 or 1, intervals can be too narrow.
- **One comparison at a time.** No correction is made for comparing many metrics or many runs. If you test 20 metrics, about one may look "different" by chance.
- **No "significant" label.** osel reports whether the paired CI excludes zero, at the stated confidence. For pass/fail metrics with `--paired-method auto` it also prints the exact McNemar p-value. It does not decide what matters for your use case.
- **Seeds.** Intervals are reproducible for a given seed, but a different seed gives slightly different bounds. Treat the bounds as approximate.

## Compatibility rules

`osel compare` refuses (exit 2) when:

- the dataset identity differs (the data changed);
- a shared metric's `version` or direction differs;
- the runs share no metrics.

`--allow-incompatible` shows aggregate deltas only, with **no** paired statistics, and labels the output `INCOMPATIBLE`. Never publish such comparisons as like-for-like.

## Regression checks

`osel check` flags a metric as a regression when **any** of these is true:

1. it is missing from the current run;
2. the current run could score **no** examples for it (the baseline could);
3. **more examples failed** than in the baseline, through prediction errors, missing predictions or scoring errors. `--max-new-errors N` allows N extra failures (default 0);
4. both runs scored examples, but **none in common**, so nothing could be compared;
5. its mean, over the examples scored in both runs, degraded by more than the allowed tolerance:
    - `--tolerance X` sets the default allowed absolute degradation;
    - `--max-drop metric=X` sets a per-metric limit (repeatable);
    - `--require-ci` additionally requires the paired CI to exclude zero, which ignores noise-level changes.

### When an interval is not informative

A bootstrap interval has **zero width** when only one example is paired, or when every per-example difference is identical. A zero-width interval at a non-zero value would "exclude zero" without any evidence about noise, so osel handles it explicitly:

- **One paired example:** `ci_excludes_zero` is `null` and the comparison says why. `--require-ci` does not count it as evidence.
- **All differences identical and non-zero:** the evidence is that every example moved the same way. osel uses a two-sided sign test: the chance of that under "no real change" is `2 × 0.5ⁿ`. It counts as evidence only when that is below `1 − confidence`, i.e. **n ≥ 6 at 95%**. Below that, `ci_excludes_zero` is `null` with a note.
- **All differences exactly zero:** the runs agree on every example; the interval `[0, 0]` is reported as including zero.

The plain tolerance rule (without `--require-ci`) is unaffected: a degradation beyond tolerance still fails the check.

### Warnings shown with every comparison

`osel compare` and `osel check` print (and include in `--json` as `warnings`):

- **Small samples:** fewer than 30 paired examples for a metric. Percentile bootstrap intervals are unreliable there.
- **Uninformative intervals:** the cases above.
- **Several metrics:** when k ≥ 2 metrics have intervals, the chance that *at least one* excludes zero by noise alone is about `1 − confidence^k` if the metrics were independent (14% for three metrics at 95%), and up to `k × (1 − confidence)` otherwise. osel does not adjust the intervals. Pick one primary metric before looking at results, and treat the others as supporting evidence.

### When the runs did not score the same examples

If some examples failed in only one run, each run's own mean covers different questions, and their difference can point the wrong way. For example, a baseline that crashed on 50 easy questions can look worse than a current run that answered them, even if the current run got 10 of the other questions wrong that the baseline got right.

So `delta`, the result label and rule 5 use only the examples scored in **both** runs, the same ones as the interval. osel warns when this happens and prints each run's own mean as well. In `--json`, `scored_sets_differ` is `true`, `paired_baseline_mean` and `paired_current_mean` are the shared means, and `baseline_mean` and `current_mean` stay each run's own.

The shared examples are not a random sample: a system often fails on its hardest questions. Rule 3 fails the check when the current run has **more** failures than the baseline. It compares the two totals, not which examples failed: if ten examples newly fail and ten others stop failing, the totals match and rule 3 does not fire. The warning still appears, because the scored examples differ. Failures in the baseline do not fail a check either, so fix or rerun them.

**Up to 0.1.0a6**, `delta` and the label compared the two runs' own means. They could say "improved" while the interval was entirely on the worse side.

## Exact intervals for pass/fail metrics (`--paired-method auto`)

The default paired interval is a percentile bootstrap. For **pass/fail metrics** (every paired score is 0 or 1, such as `exact_match` or `contains`) on small eval sets, that interval is too narrow. In our simulation it contained the true difference as rarely as 51% of the time at n = 10 and 75% at n = 20, against a nominal 95% (see `operations/acceleration/statistics/coverage-exact.md` in the repository).

With `--paired-method auto` (`compare_runs(..., paired_method="auto")` in Python), osel uses an exact method for those metrics and keeps the bootstrap for graded ones:

- **Interval:** Newcombe's hybrid score interval for the difference of paired proportions (Newcombe 1998, *Statistics in Medicine* 17:2635–2650, method 10). It is closed form and does not depend on the seed. In the same simulation its coverage was 0.94–1.00 at every n from 10 to 200. It is conservative, and therefore wider, at small n.
- **Exact McNemar p-value:** computed from the discordant pairs. *b* counts examples that went from pass to fail and *c* those that went from fail to pass. Under "no change", b ~ Binomial(b + c, ½) (McNemar 1947). It is reported next to the interval. The decision (`ci_excludes_zero`, `--require-ci`) uses the interval.
- **Output:** the comparison records `paired_method` (`bootstrap` or `exact-binary`), `discordant_b`, `discordant_c` and `mcnemar_p` for each metric.

Assumptions: examples are independent, with no clustered items and one prediction per example. A small sample still gives a wide interval, and osel still warns about it. This method has **not yet been independently reviewed**.

The default is still `bootstrap`, so existing verdicts do not change. When a metric is pass/fail and the bootstrap is in use, `osel compare` adds a warning suggesting `--paired-method auto`. A future release may make `auto` the default. That change will be announced in the changelog first.

## Checking multiple metrics

Run `osel check --baseline B --current C --require-ci --paired-method auto --p-adjust holm`
to control the chance of a false positive across metrics. The default, `--p-adjust none`,
keeps the existing decision rule.

Holm adjustment ranks all available McNemar p-values from smallest to largest,
including metrics that improved. Multiply each by the number of tests remaining
(including itself), take the running maximum, and cap at 1. For example, raw values
of 0.01, 0.03 and 0.20 become 0.03, 0.06 and 0.20. At 95% confidence only the
first clears the strict 0.05 threshold. The drop must also exceed its tolerance
and the paired interval must exclude zero.

Metrics without p-values stay in the report with a warning and cannot trigger
a mean regression under Holm. This includes every metric under the default
bootstrap method. Missing metrics, unscored runs and excess errors still fail
independently. Holm requires `--require-ci`.

## Repeated runs (`osel compare-repeated`)

A single run per side only measures **data noise**: which examples happen to be in the eval set. Nondeterministic systems (sampling, temperature, tool timing) also vary from run to run. Run each side several times on the same dataset and compare them together:

```bash
osel compare-repeated --baseline b1.json b2.json b3.json --current c1.json c2.json c3.json
```

Each example's score is averaged over its runs on each side, and the per-example differences get the usual paired bootstrap interval. With at least two runs per side, the standard error of the difference is also split into two parts, following Wang, *Measuring all the noises of LLM Evals* (arXiv 2512.21326):

- **prediction (run-to-run)**: estimated from the within-example variance across runs (denominator *k* − 1), divided by the number of runs. More runs shrink this part.
- **data (which examples)**: the remainder, clipped at 0. Only more examples shrink this part.

`total² = prediction² + data²`. If prediction noise dominates, add runs; if data noise dominates, add examples. All runs must be comparable: same dataset identity and metric versions. The interval treats examples as independent; see the next section.

## What the intervals mean, and what they don't

- A 95% paired CI of `[-0.12, -0.03]` means: if these examples are representative and independent, resampling them suggests the true mean difference is likely in that range.
- It does **not** mean there is a 95% chance the change is real, and it says nothing about examples unlike those in your dataset.
- It does **not** account for randomness inside your system (e.g. sampling temperature). For that, run the system several times and compare the runs.
- A CI that includes 0 does **not** prove "no change". It means this data cannot tell.
