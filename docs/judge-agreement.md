---
title: "Is your LLM judge reliable? Check it against human labels"
description: "Measure how well an LLM judge agrees with human labels: raw agreement, Cohen's kappa, sensitivity and specificity, each with a confidence interval."
---

# Is your LLM judge reliable?

Many evals score answers with an LLM judge ("is this answer correct?", "rate helpfulness 1-5").
The judge's verdicts then decide which model wins. Before trusting them, check on a sample how
often the judge agrees with careful human labels, and how uncertain that check is.
`osel agreement` does this.

!!! note "Needs osel 0.1.0a7 or later"
    Older versions say `invalid choice: 'agreement'`. Update with `pip install --upgrade --pre osel`.

```console
$ osel agreement human.jsonl judge.jsonl --reference a --positive pass
```

It reads two sets of labels keyed by example ID and reports agreement with a confidence
interval for every number. Each side can be:

- an osel **run record** (a run ID or a run file): the per-example scores of one metric
  (`--metric NAME` if the run has several);
- a **JSON object** `{"q001": "pass", "q002": "fail", ...}`;
- a **JSON array or JSON Lines** file of `{"id": "q001", "label": "pass"}` rows
  (`--field NAME` reads another field, e.g. `score`).

Labels may be text, numbers or `true`/`false` (read as 1/0). `null` means "not labelled": the
item is left out and counted in a warning.

## Worked example: a pass/fail judge

The folder `examples/judge-agreement/` holds invented data (`make_data.py` regenerates it): 200
answers that people marked `pass` or `fail`, and the verdicts of an LLM judge on the same
answers. Three judge calls failed, so the judge file has 197 rows.

```console
$ cd examples/judge-agreement
$ osel agreement human_pass_fail.jsonl judge_pass_fail.jsonl --reference a --positive pass
Agreement: human_pass_fail (A) vs judge_pass_fail (B)
Items: 197 labelled by both (3 only in A, 0 only in B)
Kind: categorical (2 labels)

  Raw agreement            0.898 (177/197)  95% CI [0.848, 0.933] Wilson
  Cohen's kappa            +0.471  95% CI [0.257, 0.646]
  PABAK                    +0.797   prevalence index +0.787, bias index -0.051 (positive = 'pass')
  Positive agreement       0.943   negative agreement 0.524

Confusion matrix (rows: A, columns: B)
        fail pass
  fail    11   15
  pass     5  166

judge_pass_fail judged against reference human_pass_fail (positive = 'pass')
  Sensitivity              0.971 (166/171)  95% CI [0.933, 0.987] Wilson
  Specificity              0.423 (11/26)  95% CI [0.255, 0.611] Wilson
  PPV (precision)          0.917 (166/181)  95% CI [0.868, 0.949] Wilson
  NPV                      0.688 (11/16)  95% CI [0.444, 0.858] Wilson

Warnings:
  - 3 labelled ID(s) only in human_pass_fail and 0 only in judge_pass_fail were left out; statistics use the 197 IDs labelled on both sides. If the missing items are not a random subset (e.g. the judge failed on hard items), agreement is overstated
  - label 'pass' makes up 89% of all labels (raw agreement 0.898, kappa 0.471). When one category dominates, kappa can be low even when agreement is high (the kappa paradox, Feinstein & Cicchetti 1990); read kappa together with raw agreement, the confusion matrix and, for two categories, PABAK and positive/negative agreement
  - rare label: judge_pass_fail uses 'fail' for 16 of 197 items (fewer than 10 or under 10%). Kappa and its interval depend heavily on these few items, and bootstrap coverage falls below the nominal level
```

How to read it:

- **90% raw agreement sounds good, but almost everything passes.** If 87% of answers pass, a
  judge that says `pass` every time agrees 87% of the time. Cohen's kappa corrects for this
  chance agreement: 0.47, with an interval from 0.26 to 0.65, which is moderate at best.
- **The disagreements are one-sided.** The confusion matrix shows the judge passed 15 of the
  26 answers people failed. Its specificity is 0.42 (interval 0.26 to 0.61): it misses more
  than half of the bad answers. Its sensitivity (0.97) is high, so it rarely fails good ones.
  This judge is **too lenient**, and it will overstate every model's pass rate.
- **The specificity interval is wide** because only 26 answers failed. To pin it down, label
  more failing answers, not more answers overall.
- **PABAK and positive/negative agreement** separate the two kinds of agreement: 0.94 on
  `pass`, only 0.52 on `fail`.

`--reference a` says the first file is the ground truth. Without it you get the symmetric
statistics only (agreement, kappa, confusion matrix), which is the right choice when neither
side is known to be correct, for example two human annotators. `--positive` names the label
that counts as "positive"; it defaults to `1` for 0/1 labels and is required otherwise.

## Scores on a scale (1-5 ratings)

Integer labels with at most 10 levels are treated as **ordinal** (override with
`--kind categorical|ordinal|numeric`). For these osel adds quadratic-weighted kappa, Spearman
and Pearson correlations and the mean difference, so a judge that is off by one point is
treated differently from one that is off by four:

```console
$ osel agreement human_scores.json judge_scores.json
Agreement: human_scores (A) vs judge_scores (B)
Items: 60 labelled by both (0 only in A, 0 only in B)
Kind: ordinal (5 labels)

  Raw agreement            0.633 (38/60)  95% CI [0.507, 0.744] Wilson
  Cohen's kappa            +0.526  95% CI [0.383, 0.678]
  Weighted kappa (quad.)   +0.845  95% CI [0.751, 0.908]
  Spearman                 +0.861  95% CI [0.769, 0.922]
  Pearson                  +0.864  95% CI [0.784, 0.921]
  Mean difference (B - A)  +0.250  95% CI [0.083, 0.433]
  Mean |B - A|             0.417

Confusion matrix (rows: A, columns: B)
           1    2    3    4    5
     1     3    3    1    0    0
     2     0    4    4    1    0
     3     0    1    7    2    1
     4     0    0    3    9    5
     5     0    0    0    1   15
```

The judge matches the human score exactly only 63% of the time, but it is rarely far off
(weighted kappa 0.85). The **mean difference** shows a systematic bias: the judge scores a
quarter point higher, and the interval excludes zero. A judge can rank answers in the right
order (high Spearman) and still be biased upward, so check both.

Continuous scores (for example 0.0-1.0 similarity) get Pearson, Spearman, the mean difference
and the mean absolute difference.

## Method

| Statistic | Definition | Interval |
|---|---|---|
| Raw agreement | share of items with identical labels | Wilson score (Wilson 1927) |
| Cohen's kappa | (p_o − p_e) / (1 − p_e), with p_e from each rater's own label rates (Cohen 1960) | percentile bootstrap |
| Weighted kappa | 1 − Σ w·observed / Σ w·expected, w = (v_i − v_j)² (Cohen 1968); with these weights it equals an intraclass correlation (Fleiss & Cohen 1973) | percentile bootstrap |
| Prevalence / bias index, PABAK | (a − d)/n, (b − c)/n, 2·p_o − 1 for a 2×2 table (Byrt, Bishop & Carlin 1993) | — |
| Positive / negative agreement | 2a/(2a+b+c), 2d/(2d+b+c) (Cicchetti & Feinstein 1990) | — |
| Sensitivity, specificity, PPV, NPV | proportions against the reference rater | Wilson score |
| Pearson, Spearman | Spearman = Pearson correlation of average ranks (ties share their mean rank) | percentile bootstrap |
| Mean difference | mean of (B − A) | percentile bootstrap (`paired_difference`) |

- **Bootstrap:** items are resampled with replacement, keeping each item's two labels
  together (Efron & Tibshirani 1993). Draws use `random.Random(seed)` exactly like osel's
  paired comparison, so results are reproducible (`--seed`, default 0; `--resamples`,
  default 1000; `--confidence`, default 0.95). A statistic can be undefined on a resample
  (kappa when the resample holds a single label, a correlation when one side is constant).
  Such resamples are left out, which biases the interval: in simulations coverage of a nominal
  95% interval fell to 0.70-0.88 with rare labels, and to 0.25 when more than 5% of resamples
  were dropped. So:
    - up to 5% dropped: the interval is shown but marked **unreliable**, with the percentage
      (text output and `ci_note` in JSON);
    - more than 5% dropped: **no interval** is reported (`ci_low`/`ci_high` are `null`, `ci_note`
      says why).
  In both cases a warning gives the count. Label more items of the rare category.
- **Weighted kappa uses label values**, not positions: on a 1-5 scale where nobody used 3,
  a 2-vs-4 disagreement still counts as two steps. This equals scikit-learn's
  `cohen_kappa_score(..., weights="quadratic")` only when the labels are consecutive integers
  covering the whole range (or when you pass that full range as `labels=`). With unevenly
  spaced levels the two differ, sometimes a lot (levels {1, 2, 5}: +0.128 by value, −0.056 by
  position on one test set), and osel warns.
- **Alignment** follows `osel compare`: statistics use only IDs labelled on both sides; IDs on
  one side only are listed in the JSON output (`only_in_a`, `only_in_b`) and warned about. No
  shared IDs, mixed label types (text on one side, numbers on the other), duplicate IDs
  (repeated rows, repeated keys in a JSON object, repeated example IDs in a run record),
  missing or `null` IDs and non-finite numbers are invalid input (exit code 2).

### Warnings

- **Small samples:** fewer than 30 paired items. Bootstrap intervals are unreliable there;
  label more items.
- **Kappa paradox:** one label makes up 80% or more of all labels. Kappa then depends heavily
  on prevalence and can be low despite high agreement (Feinstein & Cicchetti 1990); read it
  with raw agreement, the confusion matrix, PABAK and positive/negative agreement.
- **Rare label:** a rater uses some label fewer than 10 times or on under 10% of items
  (categorical labels). Kappa then rests on a handful of items and its bootstrap interval
  undercovers.
- **Unevenly spaced levels** (ordinal): weighted kappa by value differs from position-based
  tools; see above.
- **Undefined resamples:** see Bootstrap above.
- **Rater bias:** for two labels, the raters' positive rates differ by 10 points or more
  (|bias index| ≥ 0.1).
- **Missing items:** IDs on one side only. If the judge failed on the hardest items, agreement
  on the rest is optimistic.

### Validation

Every statistic was cross-checked against independent implementations: scikit-learn
(`cohen_kappa_score`, `confusion_matrix`), SciPy (`pearsonr`, `spearmanr`, and
`scipy.stats.bootstrap` with paired percentile resampling) and statsmodels
(`proportion_confint(method="wilson")`), on random binary, three-class, ordinal (including an
unused scale point) and continuous cases and on edge cases (perfect agreement, total
disagreement, a constant rater, n = 2). The reference values are stored in
`tests/fixtures/agreement/reference.json` and checked by `tests/test_agreement.py`; point
estimates match to 1e-9, bootstrap intervals within 0.03. To regenerate them, run
`scripts/agreement_reference.py` in a throwaway environment (those libraries are not osel
dependencies).

### Python API

```python
from osel.agreement import agreement, load_labels, render_agreement

human = load_labels("human.jsonl")
judge = load_labels("judge.jsonl")
report = agreement(human.labels, judge.labels, reference="a", positive="pass")
print(render_agreement(report))
report.to_dict()  # same content as --json
```

The building blocks are in `osel.stats`: `cohen_kappa`, `confusion_matrix`, `kappa_weights`,
`pearson`, `spearman`, `average_ranks`, `paired_bootstrap_ci`, `two_by_two` (prevalence and
bias indices, PABAK, positive/negative agreement) and `wilson`.

!!! note
    Agreement with humans on a sample tells you how far to trust the judge **on items like
    that sample**. Draw it at random from the items the judge will score, and re-check when
    the judge prompt, judge model or task changes. Human labels have errors too: if two
    annotators disagree with each other as often as with the judge, the judge may be as good
    as the humans.

## References

- Byrt, T., Bishop, J. & Carlin, J. B. (1993). Bias, prevalence and kappa. *Journal of
  Clinical Epidemiology* 46(5):423–429.
- Cicchetti, D. V. & Feinstein, A. R. (1990). High agreement but low kappa: II. Resolving the
  paradoxes. *Journal of Clinical Epidemiology* 43(6):551–558.
- Cohen, J. (1960). A coefficient of agreement for nominal scales. *Educational and
  Psychological Measurement* 20(1):37–46.
- Cohen, J. (1968). Weighted kappa: nominal scale agreement with provision for scaled
  disagreement or partial credit. *Psychological Bulletin* 70(4):213–220.
- Efron, B. & Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Feinstein, A. R. & Cicchetti, D. V. (1990). High agreement but low kappa: I. The problems of
  two paradoxes. *Journal of Clinical Epidemiology* 43(6):543–549.
- Fleiss, J. L. & Cohen, J. (1973). The equivalence of weighted kappa and the intraclass
  correlation coefficient as measures of reliability. *Educational and Psychological
  Measurement* 33(3):613–619.
- Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference.
  *Journal of the American Statistical Association* 22(158):209–212.
