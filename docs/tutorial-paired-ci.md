---
title: "Did your model improve? Overlapping vs paired confidence intervals"
description: "Two models score 70% and 75% and their confidence intervals overlap. Why that does not settle it, and how a paired interval does."
---

# Did your model actually improve? Paired confidence intervals in 5 minutes

Model v2 scores **75%**, model v1 scores **70%**, both on the same 200 test examples. Is v2 better, or is that 5-point gap noise?

This tutorial shows a common mistake (comparing two separate confidence intervals), why it can tell you "can't tell" when the answer is actually clear, and how a **paired** comparison fixes it. Everything below is real output from the files in [`examples/tutorials/paired-ci`](https://github.com/orridian/osel/tree/main/examples/tutorials/paired-ci).

## Setup (1 minute)

```bash
pip install --pre osel
git clone https://github.com/orridian/osel.git
cd osel/examples/tutorials/paired-ci
```

The folder contains a sentiment-style dataset of 200 labelled examples and two prediction files. The data is **synthetic**, so we know the truth exactly: v2 fixes 12 of v1's mistakes and introduces 2 new ones. `make_data.py` regenerates it.

## Step 1: evaluate each model

```bash
osel eval run config_v1.yaml --output v1.json
osel eval run config_v2.yaml --output v2.json
```

```text
  metric                mean                95% CI      n  errors  better
  exact_match         0.7000      [0.6350, 0.7600]    200       0  higher      (v1)
  exact_match         0.7500      [0.6900, 0.8050]    200       0  higher      (v2)
```

## The common mistake: comparing the two intervals

v1's interval goes up to 0.760 and v2's starts at 0.690. **They overlap**, so it's tempting to conclude "the difference could be noise."

That reasoning throws information away. Each interval describes how uncertain a score is *across different possible test sets*, mostly because some examples are hard and some are easy. But both models were tested on **the same** examples. The hard examples are hard for both, so that source of uncertainty mostly cancels when you look at the *difference* example by example.

## Step 2: compare them pairwise

```bash
osel compare v1.json v2.json
```

```text
  metric            baseline   current     delta      n             paired 95% CI  result
  exact_match         0.7000    0.7500   +0.0500    200          [0.0150, 0.0900]  IMPROVED
```

For each of the 200 examples, osel computes *v2's score minus v1's score*. That gives +1 on 12 examples, −1 on 2, and 0 on the other 186. It then bootstraps the mean of those differences. The interval **[+0.015, +0.090] excludes 0**: at 95% confidence, v2 really is better on this kind of data.

Same data, same models. The unpaired view says "can't tell", the paired view says "improved by about 1.5 to 9 points."

## Step 3: gate it in CI

Swap the roles to pretend someone shipped v1 *after* v2:

```bash
osel check --baseline v2.json --current v1.json --require-ci
echo $?   # 1
# PowerShell: Write-Output $LASTEXITCODE
```

```text
CHECK FAILED: 1 regression(s)
  - exact_match: mean degraded by 0.05 (allowed 0)
```

`--require-ci` fails the check only when the paired interval excludes 0, so a regression that is just noise doesn't block the merge. See [CI integration](ci-integration.md) for the GitHub Action.

## When paired intervals can't help you

- **Different test sets.** Pairing needs the *same* example IDs. osel refuses to compare runs whose dataset changed.
- **Few examples.** Below about 30 paired examples, bootstrap intervals are unreliable, and osel warns you. With a single example, or a handful that all changed the same way, osel reports the interval as *not informative* instead of pretending.
- **Many metrics.** Check five metrics at 95% and one will look "significant" by luck far more often than 5% of the time. osel warns about this. Pick one primary metric in advance.
- **Nondeterministic models.** If your model gives different answers each run (an LLM at temperature > 0, for example), one run is one sample. Run each side several times and use [`osel compare-repeated`](statistics.md#repeated-runs-osel-compare-repeated).

Details and assumptions: [Comparing runs & statistics](statistics.md).

## Try it on your own models

Already have a score per question? Use [`osel import scores`](compare-scores.md). To let osel do the scoring:

Export each model's predictions as `{"id": ..., "output": ...}` lines for the same test set, then run steps 1–2. The [scikit-learn guide](howto-sklearn.md) shows the export for a classifier.

Questions or confusing bits? Tell us in [Discussions](https://github.com/orridian/osel/discussions). This tutorial is new, and feedback improves it.
