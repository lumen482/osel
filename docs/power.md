---
title: "How many eval questions do I need to compare two models?"
description: "Work out how many questions an LLM eval needs to detect a given accuracy gap, or the smallest gap your benchmark can detect, with exact McNemar power."
---

# How big a gap can your benchmark resolve?

`osel power` answers the question to ask *before* comparing two models: with this many
questions, how large must a pass/fail accuracy gap be before the exact McNemar test (the test
`osel compare --paired-method auto` reports) reliably detects it?

The answer depends on two numbers:

- **questions** `N` — the paired questions both systems answered;
- **disagreement rate** `R` — the fraction of questions where one system passes and the other
  fails. Only these questions carry information about which system is better.

## Worked example

Two code models scored on HumanEval (164 problems) typically disagree on about 15% of them:

```console
$ osel power --questions 164 --disagreement 0.15
With 164 questions and 15.0% disagreement, the exact McNemar test detects a gap of 8.7 points or more with 80% power (alpha=0.05). Smaller true gaps will often look like ties.
```

So on HumanEval a real gap under **8.7 points** is missed more than 20% of the time; a real
5-point gap is detected only about 30% of the time. At the same 15% disagreement
(80% power, alpha 0.05):

| Benchmark | Questions | Minimum detectable gap |
|---|---|---|
| HumanEval | 164 | 8.7 points |
| SWE-bench Verified | 500 | 5.0 points |
| MMLU | 14,042 | 0.9 points |

All numbers above are computed by `osel power`, not approximated.

Going the other way — how many questions are needed for a given gap:

```console
$ osel power --gap 0.02 --disagreement 0.15
To detect a 2.0-point gap at 15.0% disagreement with 80% power (alpha=0.05), you need about 3028 paired questions.
```

## Estimating the disagreement rate from your own runs

If you already have two runs on the same dataset, let osel measure `R` (and use the number of
shared questions as `N`):

```console
$ osel power --from-runs baseline.json current.json
```

Use `--metric NAME` when the runs have more than one 0/1 metric. Add `--json` for
machine-readable output. Invalid input exits with code 2.

## Method

Each question is discordant with probability `R`. Given `D` discordant questions, the number
won by the second system is Binomial(`D`, (1 + gap/`R`)/2), so the expected accuracy difference
is the gap. The two-sided exact McNemar test rejects when the smaller discordant count is at or
below a threshold computed with exact integer arithmetic for each `D`. Power is the exact sum
over `D` and the discordant split (tails of negligible mass, far below 1e-20, are skipped).
With gap 0 the result is the test's true size, which is at most alpha.

Python API: `osel.stats.mcnemar_power(n, p_discordant, delta, alpha=0.05)`,
`min_detectable_difference(n, p_discordant, power=0.8, alpha=0.05)` and
`questions_needed(delta, p_discordant, power=0.8, alpha=0.05)`.

!!! note
    Power assumes questions are independent and the disagreement rate is known. A rate
    estimated from two runs is itself noisy, especially on small benchmarks.

For the minimum detectable gap of about 70 widely used AI benchmarks, see the
[benchmark power table](benchmark-power.md).
