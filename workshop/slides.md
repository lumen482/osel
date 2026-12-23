---
marp: true
theme: default
paginate: true
size: 16:9
title: "Is it really better? Comparing and gating model evaluations with osel"
style: |
  section { font-family: Georgia, "Times New Roman", serif; font-size: 28px; color: #111; }
  h1, h2 { font-family: Georgia, "Times New Roman", serif; color: #111; font-weight: normal; }
  code, pre { font-size: 0.8em; }
  table { font-size: 0.85em; }
  section.lead h1 { font-size: 1.8em; }
---

<!-- _class: lead -->
<!-- _paginate: false -->

# Is it really better?

## Comparing and gating model evaluations with osel

A 90-minute hands-on workshop

`github.com/orridian/osel` · `workshop/`

<!--
Welcome people. Introduce yourself in one sentence and say this is a hands-on session: about a
third talk, two thirds working in notebooks.
Put the short link to workshop/README.md on the board now, so people can open Colab while you talk.
-->

---

## Plan for today

| Time | |
|---|---|
| 0:00 | Setup, and why one number is not enough |
| 0:20 | **Exercise 1**: is model B really better than A? |
| 0:45 | **Exercise 2**: how many questions do I need? |
| 1:05 | **Exercise 3**: gate a prompt change in CI |
| 1:25 | Wrap-up and a 5-question exit quiz |

<!--
Edit this slide if you run the 60- or 180-minute version (see README).
Promise: everyone leaves with a CI workflow they can paste into a real repository.
-->

---

## By the end you can

1. Explain why two models scored on the **same** questions must be compared **paired**
2. Read a paired comparison: flipped questions, exact interval, McNemar p-value
3. Say how big a gap your benchmark **can** detect, and how many questions you need
4. Add a CI gate that blocks real regressions, but not noise

<!--
No statistics background needed beyond "a 95% interval is a range of plausible values".
If the room is mostly statisticians, spend less time on slides 8-10 and more on Exercise 3.
-->

---

## Setup (do this now)

1. Open the Exercise 1 link from `workshop/README.md` in Colab
2. *Runtime → Run all*
3. Wait for `osel ... ready` in the first cell's output

No API keys, no GPU, no downloads. The models are **simulated** so everyone sees the same numbers.

Local Jupyter instead? `pip install --pre osel jupyter`

<!--
Give people two minutes. Walk around. The most common problem is not running the first cell.
If Colab is blocked on the venue network, pair people with someone whose laptop works; the
notebooks are also readable on GitHub with outputs.
-->

---

## How the exercises work

- Each notebook runs top to bottom as it is
- Cells marked **TODO** are yours: predict, fill in, run
- A separate **solution** notebook has the answers. Try first!
- Work in pairs, and discuss when the notebook asks you to

<!--
Ask people to commit to a prediction before running a cell. Being wrong about a prediction is
what makes the lesson stick.
-->

---

## The question

300 benchmark questions.

| Model | Correct | Accuracy |
|---|---|---|
| A (current) | 210 | 70.0% |
| B (candidate) | 228 | 76.0% |

Your manager asks: **should we switch to B?**

<!--
Poll the room: hands up if you would switch. Most hands go up. Then ask: how sure are you?
Do not reveal the answer yet; Exercise 1 is the answer.
-->

---

## One number hides the evidence

"76% vs 70%" could come from:

- a model that is better on almost every question where they differ, or
- two models that disagree on a third of the questions, and B wins slightly more often

Same headline. **Very different evidence.**

<!--
This is the key idea of the whole workshop. Everything else is making it precise.
-->

---

## The unpaired view

Put a 95% interval around each accuracy (Wilson):

| Model | Accuracy | 95% interval |
|---|---|---|
| A | 0.700 | [0.646, 0.749] |
| B | 0.760 | [0.709, 0.805] |

The intervals **overlap**. Unpaired interval for B − A: **[−0.011, +0.131]**, includes 0.

So, no evidence? **Not so fast.**

<!--
These numbers are computed in Exercise 1, section 3, with osel.stats.wilson.
The unpaired interval treats A and B as if tested on two different random sets of questions.
But they answered the same 300 questions. That throws information away.
-->

---

## Same questions, so pair them

|  | B right | B wrong |
|---|---|---|
| **A right** | 207 | **3** |
| **A wrong** | **21** | 69 |

- 276 questions: both right or both wrong. They say **nothing** about which is better
- **24 questions flipped**: B won 21, A won 3

<!--
The diagonal cells cancel out. Only the off-diagonal ("discordant") questions carry evidence.
Ask: if A and B were equally good, how would you expect those 24 to split? About 12/12.
-->

---

## What osel reports

```
$ osel compare a.json b.json --paired-method auto
  metric       baseline  current    delta    n     paired 95% CI  result
  exact_match    0.7000   0.7600  +0.0600  300  [0.0280, 0.0926]  IMPROVED
  exact_match: exact paired interval (Newcombe score); flips 3 worse,
  21 better; McNemar exact p = 0.0002772
```

- **Exact McNemar test**: is a 21 vs 3 split plausible as coin flips?
- **Newcombe interval** for the accuracy difference, exact for pass/fail scores

<!--
Output shortened from the real run in Exercise 1. The p-value is the chance of a split at least
this lopsided (either direction) if each flip were a fair coin. It is not the probability that
B is no better.
-->

---

<!-- _class: lead -->

# Exercise 1

## Is model B really better than model A?

`exercises/01-is-b-really-better.ipynb` · 20 minutes

<!--
Start a visible 20-minute timer. Fast pairs: do section 6 (model C) carefully and write the
one-sentence explanation. At 15 minutes, warn that you will debrief in 5.
-->

---

## Debrief: same gap, different verdicts

| Comparison | Accuracy | Flips (worse / better) | McNemar p | Paired 95% CI |
|---|---|---|---|---|
| A vs B | 70.0 → 76.0 | 3 / 21 | 0.0003 | [+0.028, +0.093] |
| A vs C | 70.0 → 76.0 | 36 / 54 | 0.073 | [−0.002, +0.122] |

B and C have the **same accuracy**. Only B is shown to be better.

<!--
Ask a pair to explain why. Expected answer: C disagrees with A on 90 questions instead of 24,
so the same 6-point gap is much noisier.
-->

---

## "Inconclusive" is not "equal"

A vs C: p = 0.073, interval includes 0.

- **Wrong:** "C is no better than A."
- **Right:** "This benchmark cannot tell yet. The true gap could be about 0 or as large as
  12 points."

Next question: **could** this benchmark have told us?

<!--
This is the most common misreading of a non-significant result, including in papers.
Transition to power.
-->

---

## Power: what gap can a benchmark detect?

Two numbers decide it:

- **N**: questions both systems answered
- **R**: disagreement rate, the fraction of questions where they differ

```
$ osel power --questions 300 --disagreement 0.30
... detects a gap of 9.1 points or more with 80% power (alpha=0.05).
```

A vs C: N = 300, R = 30%. A true 6-point gap is detected only **44%** of the time.

<!--
"Detects with 80% power" means: if the true gap were this big, the exact McNemar test would
find it in 80% of benchmarks of this size. The 44% comes from osel.stats.mcnemar_power(300, 0.30,
0.06) = 0.435, and Exercise 2 checks it by simulation.
For A vs B (R = 8%) the same 6-point gap is detected 97% of the time.
-->

---

## Benchmark size matters, a lot

Smallest gap detected with 80% power, at R = 15%:

| Questions | Smallest detectable gap |
|---|---|
| 164 (HumanEval-sized) | 8.7 points |
| 300 | 6.4 points |
| 500 | 5.0 points |
| 2,000 | 2.5 points |
| 5,000 | 1.6 points |

To **halve** the gap, you need about **four times** the questions.

<!--
Numbers from osel.stats.min_detectable_difference, the same function behind osel power.
On a HumanEval-sized benchmark, a real 5-point improvement is detected only about 30% of the time.
-->

---

<!-- _class: lead -->

# Exercise 2

## How many questions do I need?

`exercises/02-how-many-questions.ipynb` · 15 minutes

<!--
Make sure people write down their guesses before running the osel power cell.
Section 5 (simulation) is for fast pairs; others can skip it.
-->

---

## Debrief: plan before you compare

To detect a **3-point** gap with 80% power:

| Disagreement rate | Questions needed |
|---|---|
| 10% | about 920 |
| 20% | about 1,800 |

Don't know R? Measure it from two runs you already have:

`osel power --from-runs a.json b.json`

<!--
Numbers from osel power --gap 0.03 --disagreement 0.10 / 0.20.
Ask: how big is your team's eval set? Is it big enough for the decisions you make with it?
-->

---

## Regression gates: the naive version

"Fail the PR if accuracy drops at all."

```
$ osel check --baseline baseline.json --current reworded.json
  exact_match  0.8200  0.8100  -0.0100  400  ...  DEGRADED (CI includes 0)
CHECK FAILED: 1 regression(s)
```

Reworded prompt: 16 tickets worse, 12 better, McNemar p = 0.57. **That is noise**, and it just
blocked a pull request.

<!--
From Exercise 3. A gate that fails on noise gets ignored or deleted within a month.
-->

---

## A gate that ignores noise

```
osel check --baseline baseline.json --current current.json \
    --require-ci --paired-method auto --max-drop exact_match=0.02
```

- `--require-ci`: a drop counts only if the paired 95% interval **excludes 0**
- `--paired-method auto`: exact interval for pass/fail metrics
- `--max-drop`: and the drop must exceed 2 points

Exit codes: **0** pass · **1** regression · **2** invalid input · **3** bug in osel

<!--
Trade-off: with --require-ci, a small eval set lets real regressions through because the
interval is wide. Use osel power to size the eval set for the gap you care about.
-->

---

## In GitHub Actions

```yaml
on: [pull_request]       # never pull_request_target
jobs:
  eval:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: python -m pip install --pre osel   # pin your tested version
      - run: osel eval run evals/config.yaml --output current.json
      - run: >-
          osel check --baseline evals/baseline.json --current current.json
          --require-ci --paired-method auto --max-drop exact_match=0.02
```

<!--
The baseline run is a committed file. Refresh it deliberately, in its own PR.
pull_request, not pull_request_target: a PR can change the eval config, and osel executes it.
-->

---

<!-- _class: lead -->

# Exercise 3

## Gate a prompt change in CI

`exercises/03-gate-a-prompt-change-in-ci.ipynb` · 20 minutes

<!--
Section 5 imports lm-evaluation-harness per-sample logs. If people use promptfoo, point them to
osel import promptfoo (same idea, see docs/howto-promptfoo.md).
-->

---

## Debrief: three candidates, one gate

| Candidate | Change | Flips (worse / better) | Gate |
|---|---|---|---|
| Reworded prompt | 82.0 → 81.0 | 16 / 12 | **pass** (exit 0) |
| Shortened prompt | 82.0 → 76.0 | 32 / 8 | **fail** (exit 1) |
| lm-eval checkpoint 2 → 1 | 66.0 → 60.0 | 23 / 8 | **fail** (exit 1) |

Already using lm-eval or promptfoo? `osel import lm-eval` / `osel import promptfoo`:
nothing is re-run or re-scored.

<!--
All three rows are from the executed Exercise 3 notebook.
-->

---

## Assumptions and limits

- Questions are **independent**. Several questions from one passage? Intervals are too narrow
- One prediction per question. Sampling with temperature > 0? Run several times and use
  `osel compare-repeated`
- The power numbers assume the disagreement rate is known. An estimate from two runs is noisy
- Many metrics at once? Pick one primary metric, or use `--p-adjust holm`

<!--
Be honest about limits; that is what makes the rest credible. The exact paired method has not
yet been independently reviewed (docs/statistics.md says so).
-->

---

## Before your next "B beats A" claim

1. Same questions for both systems? Compare **paired**
2. Report the **flips**, the paired interval, and the number of questions
3. Check what gap your benchmark **can** detect (`osel power`)
4. Inconclusive means "cannot tell", not "equal"
5. In CI, gate on drops **beyond noise**, and commit the baseline

<!--
This is the slide people photograph. Leave it up during the quiz if you like.
-->

---

## Exit quiz (5 questions, 3 minutes)

On paper or out loud. Answers are in the facilitator guide.

<!--
Read the five questions from facilitator-guide.md, or hand out printed copies.
Go through the answers together; it takes about two minutes.
-->

---

<!-- _class: lead -->

## Thank you

Docs: statistics, power, CI integration, lm-eval and promptfoo guides

Code and these materials: `github.com/orridian/osel`

Got osel working? Optional 30-second check-in:
"I ran osel" issue form on the repository (`issues/new?template=i_ran_osel.yml`)

Workshop feedback: GitHub Discussions on the repository

<!--
Both are optional and public: ask people not to post personal or confidential data.
There is no sign-up form and no participant data collection.
-->
