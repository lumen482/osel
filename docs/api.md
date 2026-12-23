---
title: "Python API"
description: "Use osel from Python: evaluate in memory, import results, compare two runs and find regressions."
---

# Python API

Everything the CLI does is available from Python:

```python
from osel import load_config, run_evaluation, save_run, load_run, compare_runs, find_regressions
from osel.report import render_comparison

baseline = load_run("baseline.json")
current = run_evaluation(load_config("evals/config.yaml"))
save_run(current, "current.json")

cmp = compare_runs(baseline, current)          # raises IncompatibleRunsError if not comparable
print(render_comparison(cmp))
if find_regressions(cmp, per_metric={"exact_match": 0.01}):
    raise SystemExit(1)
```

## In memory (no files)

```python
import osel

examples = [
    {"id": "q1", "input": "Capital of France?", "reference": "Paris"},
    {"id": "q2", "input": "Capital of Japan?", "reference": "Tokyo"},
]

def my_system(question):          # called with each example's "input"
    return "Paris"

run = osel.evaluate(examples, predict=my_system, metrics=["exact_match"], name="v1")
print(run.aggregates["exact_match"]["mean"])   # 0.5
```

Pass `predictions={"q1": "Paris", ...}` instead of `predict=` if you already have outputs. The result is the same `RunRecord` that `osel eval run` produces: you can `save_run` it, `compare_runs` it against a file-based run of the same examples, and gate it with `find_regressions`. If `predict` raises an exception for an example, the error is recorded for that example and the run continues, as in the CLI. `osel.dataset_from_records(rows)` validates rows and returns a `Dataset` (row numbers in errors are list positions + 1).

The callable is recorded as `module:qualname` for provenance only. osel does not record or hash the function's code, so record your model or prompt version in `name`.

## Reference

| Name | Purpose |
|---|---|
| `load_dataset(path, encoding="utf-8") -> Dataset` | Load and validate; raises `InvalidInputError` with row-level `details` |
| `osel.dataset.validate_dataset(path)` | `(dataset or None, [RowError])` without raising for row problems |
| `load_config(path) -> EvalConfig` | Parse and validate a config |
| `import_lm_eval(path, *, metrics=None, filter=None, name=None, lower_is_better=())` | lm-evaluation-harness `--log_samples` file → `RunRecord` (does not save); see [the guide](howto-lm-eval.md) |
| `import_lighteval(path, *, metrics=None, name=None, lower_is_better=())` | Hugging Face lighteval details file (Parquet with `osel[lighteval]`, or a JSON Lines export) → `RunRecord` (does not save); see [the guide](howto-lighteval.md) |
| `import_promptfoo(path, *, prompt=None, provider=None, column=None, name=None)` | One column of a promptfoo `eval -o results.json` file → `RunRecord` with `pass`, `score` and named metrics (does not save); see [the guide](howto-promptfoo.md) |
| `import_deepeval(source, *, name=None, lower_is_better=(), higher_is_better=())` | A DeepEval test-run JSON file, its parsed JSON, or the `EvaluationResult` returned by `deepeval.evaluate(...)` → `RunRecord` with `pass` and, per metric, its score and `<metric> [pass]` (does not save; does not import deepeval); see [the guide](howto-deepeval.md) |
| `import_scores(path, *, id_columns="id", score_columns="score", lower_is_better=(), rows=None, where=None, name=None)` | CSV, TSV, JSON Lines or JSON file (or `.gz`) with one row per question → `RunRecord` with one metric per score column (does not save); `where` is a mapping such as `{"mode": "fast"}`; `config` records the columns, filter, row counts and unscored counts; see [the guide](compare-scores.md) |
| `evaluate(examples, *, metrics, predict=None, predictions=None, name='run', seed=0, confidence=0.95, bootstrap_samples=1000)` | In-memory evaluation → `RunRecord` (does not save) |
| `dataset_from_records(rows) -> Dataset` | Validate in-memory example dicts |
| `run_evaluation(config) -> RunRecord` | Execute (does not save) |
| `save_run(record, path)` / `load_run(path)` | Persist and read run records |
| `osel.record.RunStore(root)` | `.save()`, `.list()`, `.resolve(ref)`, `.load(ref)` |
| `compare_runs(baseline, current, allow_incompatible=False)` | → `Comparison` |
| `find_regressions(cmp, tolerance=0, per_metric=None, require_ci=False)` | → list of `Regression` |
| `osel.stats` | `mean`, `sample_std`, `quantile`, `bootstrap_mean_ci`, `paired_difference` |

Exceptions: `OselError` → `InvalidInputError` (exit code 2) → `IncompatibleRunsError`. Metrics raise `osel.errors.MetricError`.
