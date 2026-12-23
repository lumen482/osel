---
title: "Is the gap between two models real? Compare two lm-eval runs"
description: "Compare two lm-evaluation-harness models from their --log_samples files, with a paired confidence interval and an exact McNemar test."
---

# Compare two lm-evaluation-harness runs

[lm-evaluation-harness](https://github.com/EleutherAI/lm-evaluation-harness) reports one number per
task. When two models (or two prompts, or two checkpoints) differ by a point or two, that number
alone can't tell you whether the difference is real or noise from which questions happened to be in
the benchmark. osel can import lm-eval's per-sample logs and compare the two runs question by
question with a paired confidence interval.

## 1. Run lm-eval with `--log_samples`

```bash
lm_eval --model hf --model_args pretrained=MODEL_A --tasks gsm8k \
        --output_path out_a --log_samples
lm_eval --model hf --model_args pretrained=MODEL_B --tasks gsm8k \
        --output_path out_b --log_samples
```

Each run writes one `samples_<task>_<timestamp>.jsonl` file per task under the output directory.
Both runs must use the same task (and the same `--limit`, if any), so they score the same documents.

To list the files to import:

```bash
find out_a out_b -name "samples_*.jsonl"
# PowerShell: Get-ChildItem out_a, out_b -Recurse -Filter samples_*.jsonl
```

## 2. Import each file

Replace the paths, the metric and the filter with your own. If you don't know the metric or filter
names, leave the options out: when the file has more than one, osel lists them.

```bash
osel import lm-eval out_a/.../samples_gsm8k_2026-12-21T10-00-00.jsonl \
     --metric exact_match --filter strict-match -o a.json
osel import lm-eval out_b/.../samples_gsm8k_2026-12-21T11-00-00.jsonl \
     --metric exact_match --filter strict-match -o b.json
```

- `--metric` picks which lm-eval metric to import. Repeat it to import several. You can leave it out
  when the file has only one metric.
- `--filter` picks one of lm-eval's answer-extraction filters (gsm8k logs both `strict-match` and
  `flexible-extract`). It is required when the file has more than one.
- `--lower-is-better METRIC` marks a metric where smaller is better (for example a perplexity-like
  score). By default higher is better.
- The run is saved to the osel run store like `osel eval run`; `-o` also writes it to a file.

osel does not re-score anything: every example's score is the value lm-eval logged for that
document.

## 3. Compare

```bash
osel compare a.json b.json --paired-method auto
```

For 0/1 metrics such as `acc` or `exact_match`, `--paired-method auto` gives an exact paired
interval and McNemar test, and shows how many questions flipped in each direction. In CI,
`osel check --baseline a.json --current b.json --require-ci --paired-method auto` fails the build
only when a drop is larger than the noise (see [CI integration](ci-integration.md)).

## 4. Fail CI on a regression (GitHub Actions)

You can run the full loop without a GPU using the toy fixtures under `tests/fixtures/lm_eval/`:

```yaml
name: lm-eval regression check

on:
  pull_request:

permissions:
  contents: read

jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: python -m pip install "osel==0.1.0a7" # osel import lm-eval requires 0.1.0a5 or later
      - name: Import baseline and candidate lm-eval logs
        run: |
          osel import lm-eval tests/fixtures/lm_eval/samples_toy_baseline.jsonl --metric acc -o base.json
          osel import lm-eval tests/fixtures/lm_eval/samples_toy_current.jsonl --metric acc -o cand.json
      - name: Check for regression with paired CI
        run: |
          osel check --baseline base.json --current cand.json --require-ci --paired-method auto
```

To use real runs in your own repo, replace the fixture paths with your `samples_<task>_*.jsonl` files
(for example, download the baseline artifact from your default branch or commit `base.json`, and
import the candidate log produced by `lm_eval --log_samples`).

Because the toy fixtures have only 3 examples (`acc` `0.6667` vs `1.0000`), the paired 95% interval
includes zero (`[-0.2905, 0.7923]` for `base -> cand` and `[-0.7923, 0.2905]` for `cand -> base`):

- The workflow compares `base -> cand`, which prints `IMPROVED (CI includes 0)` and exits `0`. With
  the two files swapped (`cand -> base`), `--require-ci --paired-method auto` prints
  `DEGRADED (CI includes 0)` and still exits `0`, because the drop is within sampling uncertainty
  (too few questions to confirm a regression).
- Without `--require-ci`, dropping the threshold (for example
  `osel check --baseline cand.json --current base.json --max-drop acc=0.05 --paired-method auto`)
  exits `1` immediately:

```text
CHECK FAILED: 1 regression(s)
  - acc: mean degraded by 0.333333 (allowed 0.05)
```

In a real benchmark with enough paired examples, `--require-ci --paired-method auto` reports a score
drop as a regression (exit `1`) when **both** hold: the mean drop is larger than the allowed drop
(`--max-drop`), **and** the paired 95% CI excludes zero. For example, a drop of `0.06` with interval
`[-0.088, -0.038]` and `--max-drop acc=0.05` fails as a regression. The interval is not compared
directly against `--max-drop`. `osel check` also exits `1` if more examples fail than in the
baseline, or if a metric is missing. See [CI integration](ci-integration.md) for all exit codes
(`0` pass, `1` regression, `2` invalid input, `3` internal error).

## How the runs are matched

Each lm-eval sample becomes one osel example whose ID is its `doc_id`. The dataset identity is
computed from lm-eval's `doc_hash` and `target_hash` (or from the document and target themselves in
older logs that don't have the hashes). The prompt is **not** part of the identity, so a run with a
different prompt, few-shot setting or model is still comparable: that is usually the change you
want to measure. If the documents differ (another task version, another `--limit`), osel refuses to
compare the runs.

## Limitations

- Only metrics with a numeric value per sample can be imported. Corpus-level metrics such as `bleu`
  or some `f1` aggregations store intermediate values per sample and are rejected with an error.
- One file is one task. Import each task's samples file separately.
- The import uses lm-eval's per-sample value as-is. If any value is not exactly 0 or 1 (for
  example `pass@1` averaged over several generations), `--paired-method auto` uses the bootstrap
  interval for that metric instead of the exact 0/1 method.

## From Python

```python
import osel

a = osel.import_lm_eval("samples_gsm8k_a.jsonl", metrics=["exact_match"], filter="strict-match")
b = osel.import_lm_eval("samples_gsm8k_b.jsonl", metrics=["exact_match"], filter="strict-match")
print(osel.compare_runs(a, b, paired_method="auto").metrics[0])
```
