# Compare two DeepEval runs

[DeepEval](https://github.com/confident-ai/deepeval) reports a pass rate and per-metric scores for
each test run. When a new prompt or model changes them by a few test cases, the numbers alone can't
tell you whether the change is real or noise from which cases happen to be in your dataset. osel can
import DeepEval's local test-run files and compare two runs case by case, with an exact paired
interval and McNemar test. No Confident AI account is needed.

## 1. Save each test run to a file

DeepEval writes every run to disk as JSON. The simplest way to keep one file per run is to set
`DEEPEVAL_RESULTS_FOLDER`:

```bash
export DEEPEVAL_RESULTS_FOLDER=./deepeval-results
deepeval test run test_app.py      # or a script that calls deepeval.evaluate(...)
# ... change the prompt or the model ...
deepeval test run test_app.py
ls deepeval-results/               # test_run_20261221_101500.json  test_run_20261221_103012.json
```

With `evaluate()` you can also pass `display_config=DisplayConfig(results_folder="deepeval-results")`.
Each run writes `test_run_<YYYYMMDD_HHMMSS>.json`. (Older DeepEval versions wrote the same content
without the `.json` extension; osel reads it either way.)

Without a results folder, DeepEval keeps only the latest run, overwritten each time:

- `.deepeval/.latest_run_full.json` (DeepEval 3.x and later), or
- `.deepeval/.latest_test_run.json`, which holds the run under a `testRunData` key when you are not
  logged in to Confident AI. When you are logged in it holds only a link; osel says so and asks for
  one of the other files.

Copy the file away before the next run if you use these. Both runs must evaluate the same test
cases (same inputs and expected outputs, and the same names if you set them).

## 2. Import each file

```bash
osel import deepeval deepeval-results/test_run_20261221_101500.json -o a.json
osel import deepeval deepeval-results/test_run_20261221_103012.json -o b.json
```

Each test case becomes one osel example with these metrics:

| Metric | Value per test case |
|---|---|
| `pass` | 1 if DeepEval marked the test case as passed (`success`: every non-flaky metric passed), else 0 |
| *M* (e.g. `Answer Relevancy`) | the metric's score |
| *M* `[pass]` (e.g. `Answer Relevancy [pass]`) | 1 if the metric passed its threshold, else 0 |

A test case with several metrics gets all of them. A metric that errored (no score, for example a
judge-model timeout) is recorded as an error for *M* and *M* `[pass]` on that case rather than as a
0; DeepEval itself still counts that case as failed, so `pass` is 0. A metric that did not run on a
case (for example a conversational metric on a single-turn case) is also an error for that case.

The run is saved to the osel run store like `osel eval run`; `-o` also writes it to a file. osel does
not re-grade anything.

### Which way is better

osel treats every DeepEval score as better when higher. Some older DeepEval versions scored `Bias`,
`Toxicity` and `Hallucination` the other way round (a case passed when its score was *at or below*
the threshold), and the file does not record the DeepEval version. You can state a metric's
direction yourself:

- `--lower-is-better METRIC` (repeatable): a lower score is better.
- `--higher-is-better METRIC` (repeatable): a higher score is better. Use it for metrics whose pass
  rule is not a plain threshold, such as a band ("passes when the score is between 0.4 and 0.6").

Naming a metric in both is an error. For a metric you did not name, osel checks DeepEval's own
verdicts: if DeepEval passed a case scoring below the threshold, or failed one scoring above it, osel
stops with exit code 2. The message lists every such metric at once and suggests both options. For a
metric you did name, a disagreement is only a warning, since you stated the direction.

## 3. Compare

```bash
osel compare a.json b.json --paired-method auto
```

`pass` and every *M* `[pass]` metric get the exact paired interval and McNemar test, with the number
of cases that flipped in each direction. Scores are usually not 0/1, so `--paired-method auto` uses
the bootstrap for them.

For example, with the two 20-case files in osel's test suite
(`tests/fixtures/deepeval/test_run_baseline.json` and `test_run_current.json`), the current run fails
8 cases the baseline passed and passes 1 the baseline failed:

```text
  pass                0.7500    0.4000   -0.3500     20        [-0.5645, -0.0630]  DEGRADED
  pass: exact paired interval (Newcombe score); flips 8 worse, 1 better; McNemar exact p = 0.03906
```

In CI, `osel check --baseline a.json --current b.json --require-ci --paired-method auto` fails the
build only when a drop is larger than the noise (see [CI integration](ci-integration.md)); here it
exits 1.

Decide in advance which metric is your primary one (usually `pass`): comparing several metrics at 95%
each raises the chance that one of them looks significant by noise alone.

## How the runs are matched

Each test case's example ID is `<name>-<hash>`:

- `name` is DeepEval's test-case name: the `name=` you gave the `LLMTestCase` or golden, the pytest
  test name under `deepeval test run` (e.g. `test_refund[en]`), or `test_case_<position>` by default.
- `hash` is the first 12 hex digits of a SHA-256 of the case's fixed inputs, as JSON with sorted
  keys: `input`, `expected_output` and `context` for single-turn cases; the contents of the user turns,
  in order, for conversational cases (assistant turns are outputs, so they are left out).

The name alone is not enough: the default name is a position, and one pytest test can call
`assert_test` on many inputs under one name. The hash alone can't tell apart two cases with the same
inputs but different names. Together, re-running the same cases gives the same IDs. If a
default-named case is added, removed or reordered, the cases at the shifted positions get new names
with different inputs, so their IDs change and osel refuses to compare the runs ("dataset changed")
instead of pairing the wrong cases. A case whose fixed inputs are all empty (for example a
conversation with no user turns) could only be matched by its position, so osel refuses to import it
(exit code 2). Give your cases names to make them robust to reordering.

If two cases have exactly the same inputs and only DeepEval's default, position-based names
(`test_case_<n>`) tell them apart, osel imports them but warns with their count: if their order
changes between runs, their results can be swapped. Give such cases distinct names.

What the system under test produces (`actual_output`, `retrieval_context`, `tools_called`, the
assistant turns) and DeepEval's `order` are **not** part of the identity: they are what changes
between the runs you compare, and `order` follows execution order under `deepeval test run`.

## Limitations

- Only test-case-level metrics are imported. Span-level (component) metrics from `@observe` traces are
  not; osel warns when a case carries a trace.
- Classifier results (`classifications`) are only in DeepEval's in-memory results, not in the file,
  and are not imported.
- Two cases with the same name and the same inputs in one run are refused: osel can't tell their
  copies apart. Repeated runs of the same cases should be saved as separate runs and compared with
  `osel compare-repeated`.
- Files with malformed content (an integer too long for Python, a lone surrogate in the text, or
  very deep nesting) are refused with exit code 2.
- `DEEPEVAL_LOCAL_STORE=sqlite` (`deepeval.db`) is not read; use the default JSON store.
- Conversations generated by DeepEval's simulator have new user turns on every run, so two such runs
  can't be paired; osel stops with "dataset changed". A conversation's scenario and expected outcome
  are not part of its identity.
- Two metrics with the same name on one case (for example two `GEval` metrics both called
  `Correctness`) are refused; give them distinct names. A metric called `pass`, or one ending in
  ` [pass]` that clashes with another metric's pass column, is rejected too.

## From Python

```python
import osel

a = osel.import_deepeval("deepeval-results/test_run_20261221_101500.json")
b = osel.import_deepeval("deepeval-results/test_run_20261221_103012.json")
print(osel.compare_runs(a, b, paired_method="auto").metrics[0])
```

You can also import the `EvaluationResult` that `deepeval.evaluate(...)` returns, without writing a
file (osel does not import DeepEval itself; it reads the result's `test_results`):

```python
from deepeval import evaluate
import osel

result = evaluate(test_cases=cases, metrics=[AnswerRelevancyMetric(), correctness])
run = osel.import_deepeval(result, name="prompt-v2")
osel.save_run(run, "prompt-v2.json")
```

Cases imported this way get the same IDs as when imported from the run's file.
