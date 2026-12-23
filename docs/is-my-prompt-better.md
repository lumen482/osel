---
title: "My prompt passes 42 of 50 tests, the old one 38. Is it better?"
description: "Two prompts, 50 tests, 38 against 42 passes. Why the totals cannot tell you which is better, how many tests must flip, and how many tests you need."
---

# My prompt passes 42 of 50 tests, the old one 38. Is it better?

**You can't tell yet.** With the same 50 tests on both sides, a net gain of 4 tests never reaches
the usual 5% significance level, whichever tests changed. The new prompt may well be better, but
this result would not be surprising if it were not.

## The totals hide what matters

Tests that pass with both prompts, or fail with both, say nothing about which prompt is better.
Only the tests that **changed** do. The same 38 and 42 can come from very different changes:

| Newly passing | Newly failing | Total | 95% interval for the change | Exact McNemar p |
|---:|---:|---|---|---:|
| 4 | 0 | 38 to 42 | -0.8 to +17.6 points | 0.125 |
| 5 | 1 | 38 to 42 | -2.4 to +18.9 points | 0.219 |
| 7 | 3 | 38 to 42 | -5.1 to +21.1 points | 0.344 |
| 10 | 6 | 38 to 42 | -7.8 to +23.4 points | 0.454 |

Every interval includes 0. The last row is also a different story from the first: a prompt that
breaks 6 tests that used to work deserves a look, whatever the total says.

## How lopsided do the changes have to be?

Count the tests whose result changed, then look at how they split. To get p below 0.05:

| Tests that changed | Newly passing, at least | Newly failing, at most | Exact McNemar p |
|---:|---:|---:|---:|
| 6 | 6 | 0 | 0.031 |
| 8 | 8 | 0 | 0.008 |
| 10 | 9 | 1 | 0.021 |
| 15 | 12 | 3 | 0.035 |
| 20 | 15 | 5 | 0.041 |
| 30 | 21 | 9 | 0.043 |

With five or fewer changed tests, no split gets there.

??? note "Reproduce both tables"

    ```python
    from osel.stats import mcnemar_exact, newcombe_paired_interval

    for worse, better in [(0, 4), (1, 5), (3, 7), (6, 10)]:
        iv = newcombe_paired_interval(38 - worse, worse, better, 12 - better)
        print(better, worse, f"[{iv.low:+.3f}, {iv.high:+.3f}]  p = {mcnemar_exact(worse, better):.3f}")

    for flips in (6, 8, 10, 15, 20, 30):
        better = next(b for b in range((flips + 1) // 2, flips + 1) if mcnemar_exact(flips - b, b) < 0.05)
        print(flips, better, flips - better, f"p = {mcnemar_exact(flips - better, better):.3f}")
    ```

## Check your own two prompts

- **promptfoo:** [compare two result files, or two prompts in one file](howto-promptfoo.md).
- **Your own script, CSV or JSONL:** [compare two files of scores](compare-scores.md).
- **lm-evaluation-harness:** [compare two sample files](howto-lm-eval.md).

Each one prints the interval, the number of tests that flipped each way and the p-value.

## How many tests would be enough?

That depends on the gap you care about and on how often the two prompts disagree. If they disagree
on 20% of tests:

```console
$ osel power --gap 0.08 --disagreement 0.2
To detect a 8.0-point gap at 20.0% disagreement with 80% power (alpha=0.05), you need about 258 paired questions.
$ osel power --questions 50 --disagreement 0.2
With 50 questions and 20.0% disagreement, the exact McNemar test detects a gap of 17.6 points or more with 80% power (alpha=0.05). Smaller true gaps will often look like ties.
```

So 50 tests are enough to catch a large change and not an 8-point one. See [Power](power.md) for
other sizes.

## Before you decide

- **Pick the new prompt anyway?** That can be reasonable if it costs nothing and breaks nothing.
  Just don't report it as an improvement.
- **Don't add tests until the result looks good.** Choose the number of tests first.
- **Did you try many prompts?** The best of ten often wins by luck. Confirm it on fresh tests.
- **Does the same prompt score differently each time?** Then one run per prompt is not enough. See
  [repeated runs](statistics.md#repeated-runs-osel-compare-repeated).
