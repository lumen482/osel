---
title: "Command line reference"
description: "Every osel command, its main options and its exit codes."
---

# CLI reference

Global options: `--store DIR` (run store, default `.osel/runs`) · `--version` · `--help`.

| Command | Description | Key options |
|---|---|---|
| `osel dataset validate PATH` | Validate a dataset; prints identity | `--encoding`, `--json` |
| `osel eval run CONFIG` | Run an evaluation; saves it to the store | `--output/-o FILE`, `--name`, `--json`, `--quiet` |
| `osel import lm-eval SAMPLES.jsonl` | Import an lm-evaluation-harness `--log_samples` file as a run; saves it to the store ([guide](howto-lm-eval.md)) | `--metric M` (repeatable), `--filter F`, `--lower-is-better M`, `--name`, `--output/-o FILE`, `--json` |
| `osel import lighteval DETAILS.parquet` | Import a Hugging Face lighteval `--save-details` file (`details_<task>_<time>.parquet`, needs `osel[lighteval]`; or a JSON Lines export) as a run; saves it to the store ([guide](howto-lighteval.md)) | `--metric M` (repeatable), `--lower-is-better M`, `--name`, `--output/-o FILE`, `--json` |
| `osel import promptfoo RESULTS.json` | Import one (prompt, provider) column of a promptfoo `eval -o results.json` file as a run; saves it to the store ([guide](howto-promptfoo.md)) | `--prompt LABEL`, `--provider ID`, `--column N`, `--name`, `--output/-o FILE`, `--json` |
| `osel import deepeval RESULTS.json` | Import a DeepEval test run (`test_run_<time>.json` from `DEEPEVAL_RESULTS_FOLDER`, or `.deepeval/.latest_run_full.json`) as a run with per-case `pass` and per-metric score and `[pass]` metrics; saves it to the store ([guide](howto-deepeval.md)) | `--lower-is-better M`, `--higher-is-better M` (repeatable), `--name`, `--output/-o FILE`, `--json` |
| `osel import scores FILE` | Import your own scores as a run: a CSV, TSV, JSON Lines or JSON file, or a `.gz` of one ([limits](compare-scores.md#large-gzip-files)), with one row per question. Prints which columns were read, how many rows and how many are unscored, and the `osel compare` command to run next; saves the run to the store ([guide](compare-scores.md)) | `--id COL` (default `id`; repeat if a question needs several columns), `--score COL` (default `score`; repeatable, one metric each), `--rows KEY` (where a JSON object holds the rows), `--where COL=VALUE` (repeatable, all must match), `--lower-is-better COL` (repeatable), `--name`, `--output/-o FILE`, `--json` |
| `osel run show RUN` | Show a run summary | `--json` |
| `osel run list` | List stored runs — ID, creation date and name, oldest first; unreadable files show `(unreadable)` (#25). With `--json`, one object per run (`run_id`, `created_at`, `name`, `path`), and an unreadable run file is a `{"run_id": ..., "unreadable": true}` row instead of an error | |
| `osel compare BASELINE CURRENT` | Compare two runs | `--allow-incompatible`, `--paired-method bootstrap\|auto`, `--json` |
| `osel compare-repeated --baseline RUN... --current RUN...` | Compare repeated runs and split noise into run-to-run and data parts | `--json` |
| `osel report RUN` | Export a report | `--format json\|text\|markdown\|csv`, `--full`, `--output/-o` |
| `osel agreement A B` | Agreement between two raters' labels keyed by example ID, e.g. human vs LLM judge: raw agreement, Cohen's kappa, confusion matrix, weighted kappa and correlations for scores, sensitivity/specificity against a reference, all with intervals ([guide](judge-agreement.md)) | `--metric M`, `--field F`, `--kind auto\|categorical\|ordinal\|numeric`, `--reference a\|b`, `--positive LABEL`, `--names A B`, `--confidence`, `--resamples`, `--seed`, `--json` |
| `osel check --baseline B --current C` | Regression gate | `--tolerance`, `--max-drop M=X`, `--max-new-errors N`, `--require-ci`, `--p-adjust none\|holm`, `--paired-method bootstrap\|auto`, `--missing-baseline fail\|warn`, `--json` |

`RUN`, `BASELINE` and `CURRENT` accept a file path, a full run ID, a unique run-ID prefix, or `latest`. If `osel compare` or `osel check` is given a promptfoo, lm-eval, DeepEval, lighteval or scores file instead of a run, it exits 2 and prints the `osel import` command for that file. It does not import it for you. For any other JSON file it says that the file is not an osel run and links to the guide.

`osel eval run CONFIG --quiet` prints only `Saved run <id> -> <path>` — no results table and no "Also written to" line — while still saving the run and returning the same exit code. `--quiet` takes precedence over `--json` for this command.

`osel report RUN --format markdown` prints a Markdown report for pasting into a pull request or issue: a heading with the run name and ID, a line with the dataset identity and example count, a table (`metric | mean | 95% CI | n | errors`), and warnings as a bullet list.

`osel report RUN --format csv` prints one row per example: `id`, one column per metric (empty cell when not scored), and `errors` (error count), using standard CSV escaping for commas, quotes and newlines. IDs are written unchanged, so a spreadsheet may treat an ID that starts with `=`, `+`, `-` or `@` as a formula: import the `id` column as text when the dataset comes from someone else.

`osel run list --json` prints a JSON array, oldest run first, of objects with `run_id`, `created_at`, `name`, and `path` (the run file in the store). An empty store prints `[]`. The text form is unchanged: one run ID per line, or a "No runs stored" message.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success / check passed |
| 1 | Regression detected (`check` only) |
| 2 | Invalid input (dataset, config, run file, arguments, incompatible runs) |
| 3 | Internal error — a bug in osel. Set `OSEL_DEBUG=1` to print a traceback, remove any secrets, and report it |

Text output always spells statuses out (`VALID`, `DEGRADED`, `CHECK FAILED`) and never relies on colour.
