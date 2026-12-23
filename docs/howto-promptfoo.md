---
title: "Did the new prompt really win? Compare two promptfoo runs"
description: "Compare two prompts, models or promptfoo result files test by test: which tests flipped, a paired confidence interval and an exact McNemar p-value."
---

# Compare two promptfoo runs

[promptfoo](https://github.com/promptfoo/promptfoo) shows a pass rate for each prompt and provider.
When a new prompt or model moves that rate by a few tests, the number alone can't tell you whether
the change is real or noise from which tests happen to be in your suite. osel can import promptfoo's
results file and compare two runs test by test, with an exact paired interval and McNemar test.

Both prompts in one config, so in one results file? Skip to
[Files with several prompts or providers](#files-with-several-prompts-or-providers).

## 1. Write the results to a JSON file

```bash
promptfoo eval -c promptfooconfig.yaml -o baseline.json
# ... change the prompt, the model or the provider settings ...
promptfoo eval -c promptfooconfig.yaml -o current.json
```

Use a `.json` output path. Both runs must use the same tests (same `tests:` list, in the same order,
with the same vars), so they score the same cases.

## 2. Import each file

```bash
osel import promptfoo baseline.json -o a.json
osel import promptfoo current.json -o b.json
```

Each test case becomes one osel example with these metrics:

| Metric | Value per test |
|---|---|
| `pass` | 1 if promptfoo marked the test as passed (`success`), else 0. Provider errors count as 0 |
| `score` | promptfoo's grading score (`gradingResult.score`, usually the weighted mean of the assertion scores) |
| *named metrics* | each assertion `metric:` you set in the config (promptfoo's `namedScores`) |

If a named metric is missing for a test (for example because the provider returned an error and no
assertion ran), that test is recorded as an error for that metric rather than given a score.

The run is saved to the osel run store like `osel eval run`; `-o` also writes it to a file.
osel does not re-grade anything.

### Files with several prompts or providers

promptfoo evaluates every prompt against every provider, so one file can hold several columns. An
osel run holds one column. If the file has more than one, osel lists them:

```text
Error: results.json has 4 matching (prompt, provider) columns; choose one with --prompt/--provider or --column N:
  [0] prompt 'concise' x provider 'mini' (3 tests)
  [1] prompt 'verbose' x provider 'mini' (3 tests)
  [2] prompt 'concise' x provider 'openai:gpt-4.1-nano' (3 tests)
  [3] prompt 'verbose' x provider 'openai:gpt-4.1-nano' (3 tests)
```

Pick one with `--prompt LABEL` and/or `--provider ID` (the provider's `id` or its `label`), or with
`--column N`. To compare two columns of the same file, import each of them:

```bash
osel import promptfoo results.json --column 0 -o concise.json
osel import promptfoo results.json --column 1 -o verbose.json
osel compare concise.json verbose.json --paired-method auto
```

## 3. Compare

```bash
osel compare a.json b.json --paired-method auto
```

`pass` and 0/1 named metrics get the exact paired interval and McNemar test, with the number of
tests that flipped in each direction. `score` is often not 0/1 (a test with two assertions where one
passes scores 0.5), so `--paired-method auto` uses the bootstrap for it.

For example, with the two 20-test files in osel's test suite
(`tests/fixtures/promptfoo/results_baseline.json` and `results_current.json`), the current run fails 8
tests the baseline passed and passes 1 the baseline failed:

```text
  pass                0.7500    0.4000   -0.3500     20        [-0.5645, -0.0630]  DEGRADED
  pass: exact paired interval (Newcombe score); flips 8 worse, 1 better; McNemar exact p = 0.03906
```

(p = 2 × (1 + 9) / 2⁹ = 20/512.) In CI, `osel check --baseline a.json --current b.json --require-ci
--paired-method auto` fails the build only when a drop is larger than the noise (see
[CI integration](ci-integration.md)); here it exits 1.

Decide in advance which metric is your primary one (usually `pass`): comparing several metrics at 95%
each raises the chance that one of them looks significant by noise alone.

## How the runs are matched

Each test case's example ID is `<testIdx>-<hash>`, where `testIdx` is promptfoo's test index and
`hash` is the first 12 hex digits of a SHA-256 of the test's `vars` (as JSON with sorted keys).

- `testIdx` alone is a position. If a test is added, removed or reordered, later indexes point at
  different tests, and two runs would be paired wrongly without any warning.
- A hash of the vars alone can't tell apart two tests with the same vars but different assertions.

Together, re-running the same config gives the same IDs, and a changed test list gives different IDs,
so osel refuses to compare the runs ("dataset changed") instead of pairing the wrong tests. The prompt
and provider are **not** part of the identity: they are usually what you are comparing.

## Limitations

- Results format versions 2 and 3 are supported (promptfoo's `EvaluateSummaryV2`/`V3`; current
  promptfoo writes version 3). JSONL, CSV, YAML and HTML outputs are not.
- Runs made with `--repeat N` are refused, because the repetitions of a test are not independent
  examples. promptfoo 0.125.0 and later mark each repetition (`repeatGroupId`), so osel always
  detects them. Older versions give each repetition its own `testIdx` and record the repeat count
  only when it was set in the config file (`evaluateOptions.repeat` or `commandLineOptions.repeat`);
  osel refuses those files when the count is above 1. **A `--repeat` given on the command line to
  promptfoo before 0.125 is not recorded in the output file**, so osel can't recognise those
  repetitions. It imports them as separate tests and warns that several tests share the same vars.
  If you see that warning on a file from an older promptfoo, check whether the eval used
  `--repeat`. (Red-team suites and tests that differ only in their assertions can share vars
  legitimately, which is why this is a warning and not an error.) Run without `--repeat`, or use
  `osel compare-repeated` for several runs per side.
- Red-team evals generate their attack vars (`promptfoo redteam run` / `redteam generate`), and a
  new generation gives new vars, so two such runs can't be paired. osel stops with a "dataset
  changed" error rather than pairing different attacks. Runs evaluated from the same generated test
  file can be compared.
- Runs where promptfoo stripped the test vars (`PROMPTFOO_STRIP_TEST_VARS`) are still matched by
  `testIdx`, but osel can no longer detect a changed test list.
- A named metric called `pass` or `score` clashes with osel's own metrics and is rejected; rename the
  assertion `metric:` in the config.

## From Python

```python
import osel

a = osel.import_promptfoo("baseline.json")
b = osel.import_promptfoo("current.json")
print(osel.compare_runs(a, b, paired_method="auto").metrics[0])

# one column of a file with several prompts and providers
c = osel.import_promptfoo("results.json", prompt="verbose", provider="openai:gpt-4.1-nano")
```
