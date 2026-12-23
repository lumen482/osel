---
title: "Is the gap between two models real? Compare two lighteval runs"
description: "Compare two Hugging Face lighteval runs from their --save-details files, question by question, with an exact paired interval and McNemar test."
---

# Compare two lighteval runs

[lighteval](https://github.com/huggingface/lighteval) reports one score per task. When two models
(or two checkpoints, or a base model and its fine-tune) differ by a point or two, that number alone
can't tell you whether the difference is real or noise from which questions happen to be in the
benchmark. osel can import lighteval's per-sample details files and compare the two runs question
by question, with an exact paired interval and McNemar test.

## 1. Install the Parquet reader

lighteval writes its details as Parquet, so reading them needs `pyarrow`:

```bash
pip install "osel[lighteval]"
```

This needs osel 0.1.0a7 or later.
osel itself still depends only on PyYAML; the extra only adds `pyarrow`. Without it, osel can
still read a JSON Lines export of the same rows (see [below](#without-pyarrow)).

## 2. Save the details of each run

```bash
lighteval accelerate "model_name=MODEL_A" "lighteval|gsm8k|0" --save-details --output-dir out_a
lighteval accelerate "model_name=MODEL_B" "lighteval|gsm8k|0" --save-details --output-dir out_b
```

Each run writes one file per task under
`OUTPUT_DIR/details/<model>/<timestamp>/details_<task>_<timestamp>.parquet`. Runs pushed to the
Hugging Face Hub (`--push-to-hub`) have the same files in a `details_<model>` dataset repository.
Both runs must use the same task and the same `--max-samples` (if any), so they score the same
documents.

## 3. Import each file

```bash
osel import lighteval "out_a/details/MODEL_A/2026-12-21T10-00-00.000000/details_lighteval|gsm8k|0_2026-12-21T10-00-00.000000.parquet" -o a.json
osel import lighteval "out_b/details/MODEL_B/2026-12-21T11-00-00.000000/details_lighteval|gsm8k|0_2026-12-21T11-00-00.000000.parquet" -o b.json
```

Quote the paths: lighteval task names contain `|`.

- `--metric` picks which lighteval metric to import (for example `acc` or `acc_norm` on
  ARC-Challenge, `extractive_match` on gsm8k). Repeat it to import several. You can leave it out
  when the file has only one metric.
- `--lower-is-better METRIC` marks a metric where smaller is better. By default higher is better.
- The run is saved to the osel run store like `osel eval run`; `-o` also writes it to a file.

osel does not re-score anything: every example's score is the value lighteval logged for that
document.

## 4. Compare

```bash
osel compare a.json b.json --paired-method auto
```

For 0/1 metrics such as `acc` or `extractive_match`, `--paired-method auto` gives an exact paired
interval and McNemar test, and shows how many questions flipped in each direction. For example,
two public gsm8k details files (SmolLM2-1.7B fine-tune vs SmolLM3-3B, 1,319 questions each):

```text
  metric            baseline   current     delta      n             paired 95% CI  result
  extractive_match    0.3723    0.6649   +0.2926   1319          [0.2601, 0.3242]  IMPROVED
  extractive_match: exact paired interval (Newcombe score); flips 96 worse, 482 better; McNemar exact p = 8.279e-63
```

In CI, `osel check --baseline a.json --current b.json --require-ci --paired-method auto` fails the
build only when a drop is larger than the noise (see [CI integration](ci-integration.md)).

## How the runs are matched

lighteval shuffles documents (with a fixed seed) before evaluating them, so row order in the file
means nothing. osel pairs examples by a key that does not depend on order. lighteval has written
details files in three layouts, and osel reads all of them:

| lighteval version | Layout | osel example ID |
|---|---|---|
| 0.11 and later | Columns `doc`, `model_response`, `metric`. `doc.id` is the document's index in its evaluation split, set before the shuffle and before `--max-samples` | `doc.id` |
| 0.8 to 0.10 | Flat, typed columns: `example` (the query), `instruction`, `choices`, `gold`, `gold_index`, `predictions`, ..., `metrics` (a mapping per row). No document ID | First 16 hex digits of the content hash |
| 0.4 to 0.7 (and 0.3 when typed columns failed) | The same flat columns, but every cell is a string holding `str(value)`, e.g. `metrics` = `"{'acc_norm': 0}"`. Many public leaderboard details (e.g. Open Arabic LLM Leaderboard v2) use it | First 16 hex digits of the content hash |

osel reads the string cells it needs (`metrics`, `choices`, `gold`, `gold_index`) with Python's
`ast.literal_eval`, which only parses literals and never runs code. At every level of nesting it
accepts only dicts with string keys, lists (tuples become lists), strings, finite numbers, booleans
and `None`. A cell longer than 100,000 characters is refused before it is parsed, because parsing
a huge cell can use gigabytes of memory. Real cells are tens of characters; the largest in the Open
Arabic LLM Leaderboard v2 files is 20. Any of these problems is an error (exit 2) that names the
row and column. A string-cell file and a
typed flat file of the same documents get the same dataset identity, so they can be compared.

If a task evaluates more than one split, `doc.id` restarts at 0 in each split and repeats. When
that happens and the documents themselves are all different, osel keys the examples by the content
hash instead, with a warning.

In every layout each example records a SHA-256 of the document content (the query, instruction,
choices and gold answer), so the dataset identity changes if the documents change (another task
version or prompt function, another `--max-samples`). osel then refuses to compare the runs
instead of pairing the wrong rows. The model's responses and few-shot examples are not part of
the key: they are usually what you are comparing.

Because the keys differ, a run saved by lighteval 0.10 or earlier cannot be compared with one saved
by 0.11 or later. Re-run the older one, or compare runs made with versions on the same side of 0.11.

## What osel refuses or warns about

| Situation | What happens |
|---|---|
| The same `doc.id` appears twice, for different documents (a task evaluated on several splits) | Imported with a warning, keyed by the content hash instead of `doc.id` |
| The same document appears twice (or `doc.id` repeats and the content hashes do too) | Error (exit 2): the rows cannot be paired one-to-one, e.g. because several runs were concatenated |
| A string cell (lighteval 0.3 to 0.7) that is not a plain Python literal, holds another type at any level, or is longer than 100,000 characters | Error naming the row and column (and the length and limit) |
| Rows from several tasks in one file | Error: import one task's details file at a time |
| A metric value that is not a number (e.g. `bleu`, which lighteval aggregates over the whole corpus) or is missing | Error naming the metric and the example; nothing is silently dropped |
| Several generations per document (`num_samples` > 1, e.g. `pass@1:4_samples` or `maj@k`) | Imported, with a warning: each score is lighteval's per-document aggregate, so pairing is per document and both runs should use the same number of samples |
| Not a details file (e.g. the `results_*.json` file) | Error explaining which file to use |

All errors exit with code 2 and a message.

## Without pyarrow

If you can't install `pyarrow`, export the rows to JSON Lines wherever `datasets` is installed (for
example on the machine that ran lighteval) and import that file instead:

```python
from datasets import load_dataset

ds = load_dataset("parquet", data_files="details_lighteval|gsm8k|0_2026-12-21T10-00-00.000000.parquet", split="train")
ds.to_json("details_gsm8k_a.jsonl")
```

```bash
osel import lighteval details_gsm8k_a.jsonl -o a.json
```

A JSON array of the same rows works too. Parquet and JSON Lines exports of the same file give the
same dataset identity.

## Limitations

- One file is one task. Import each task's details file separately.
- Only metrics with a numeric value per sample can be imported.
- If a metric's values are not exactly 0 or 1 (for example a `pass@k` estimate), `--paired-method
  auto` uses the bootstrap interval for that metric instead of the exact 0/1 method.

## From Python

```python
import osel

a = osel.import_lighteval("details_a.parquet", metrics=["extractive_match"])
b = osel.import_lighteval("details_b.parquet", metrics=["extractive_match"])
print(osel.compare_runs(a, b, paired_method="auto").metrics[0])
```
