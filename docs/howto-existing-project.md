---
title: "Add osel to a project that already has its own evaluation code"
description: "Point osel at an existing Python function, save a baseline and check for regressions in CI, without moving your code."
---

# Add OSEL to an Existing Project

OSEL can evaluate code that already exists in your project. You do not need to move your application code into OSEL or create a separate project.

Already have a score per question, in a CSV or JSONL file? You don't need this setup: see [Compare two files of scores](compare-scores.md).

This guide shows how to organize evaluation files, connect OSEL to your existing Python code, generate a baseline, and use that baseline in CI.

## 1. Create an `evals/` Directory

Keep your application code in its existing location and create an `evals/` directory for evaluation-related files.

For example:

```text
my-project/
├── src/
│   └── calculator.py
├── evals/
│   ├── config.yaml
│   ├── data.jsonl
│   └── baseline.json
└── .gitignore
```

The `evals/` directory can contain:

- `config.yaml`: OSEL evaluation configuration.
- `data.jsonl`: Evaluation dataset.
- `baseline.json`: Committed baseline run used for regression checks.

You can use a different directory name if it fits your project.

## 2. Connect OSEL to Your Existing Code

OSEL supports evaluating a Python function directly through the `system` configuration field.

Suppose your project contains:

```python
# src/calculator.py

def add(inp: dict) -> float:
    return inp["a"] + inp["b"]
```

Create `evals/config.yaml`:

```yaml
name: calculator
dataset: data.jsonl
system: "calculator:add"
python_path: ["../src"]
metrics:
  - abs_error
  - exact_match
```

The important settings are:

- `system`: Identifies the Python function to evaluate.
- `python_path`: Adds the directory containing your Python module to Python's import path.
- `dataset`: Points to your evaluation dataset.

### Understanding `system` and `python_path`

The `system` field uses this format:

```yaml
system: "module:function"
```

For example:

```yaml
system: "calculator:add"
```

Here:

- `calculator` is the Python module name (`calculator.py` without the `.py` extension).
- `add` is the function OSEL imports and calls.

The `python_path` setting tells OSEL where to find the module:

```yaml
python_path: ["../src"]
```

Paths in `python_path` are resolved relative to the configuration file's directory. In this example, `../src` points from `evals/` to the project's `src/` directory.

The function receives one input object for each dataset example and returns a prediction that OSEL evaluates using the configured metrics.

For more configuration options, see [Evaluation config](config.md).

**Security note:** OSEL imports and executes the configured Python code using your current permissions. Configuration files are not sandboxed. Only run configurations and modules you trust.

## 3. Validate Your Dataset

Open a terminal in your project's `evals/` directory and validate the dataset:

```bash
osel dataset validate data.jsonl
```

OSEL checks the dataset structure and reports whether it is valid.

See [Dataset schema](dataset-schema.md) for the supported dataset format.

## 4. Generate a Baseline

Run the evaluation and save its result as a baseline:

```bash
osel eval run config.yaml --output baseline.json
```

OSEL also stores a local run record in `.osel/runs/`. The `--output` option creates the separate `baseline.json` file that you can commit to your repository.

Review the baseline before committing it. It represents the expected evaluation performance of your current code.

## 5. Commit the Right Files

Commit the files needed to reproduce and check your evaluation:

- `evals/config.yaml`
- `evals/data.jsonl`
- `evals/baseline.json`
- Your application code, such as `src/calculator.py`, if it is not already tracked.

Do not commit `.osel/`. It contains local run data and is intended to remain local.

Add this entry to your `.gitignore` if it is not already present:

```gitignore
.osel/
```

The `current.json` file generated during a later CI or regression check is normally temporary and does not need to be committed.

## 6. Check for Regressions

After changing your application code, run the evaluation again and save the result separately:

```bash
osel eval run config.yaml --output current.json
```

Compare it with the committed baseline:

```bash
osel check --baseline baseline.json --current current.json --max-drop exact_match=0.01
```

OSEL checks whether the current evaluation has regressed beyond the configured threshold.

Review the results before deciding whether a new baseline should be committed. Update the baseline deliberately when the change is intentional and the new performance is acceptable.

## 7. Add Evaluation to CI

You can run OSEL as part of your CI workflow so that regressions are detected automatically during pull requests.

See the [CI integration guide](ci-integration.md) for the GitHub Actions setup and other CI options.

## Summary

To integrate OSEL into an existing project:

1. Keep your application code where it is.
2. Create an `evals/` directory for the dataset, configuration, and baseline.
3. Configure `system` and `python_path` to import your existing Python function.
4. Validate the dataset and generate a baseline.
5. Commit the configuration, dataset, and reviewed baseline.
6. Keep `.osel/` and temporary evaluation outputs out of Git.
7. Add OSEL to your CI workflow to detect regressions.
