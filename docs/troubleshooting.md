# Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `cannot decode … as utf-8` | File is not UTF-8 | Pass `--encoding latin-1` (or the correct encoding), or set `encoding:` in the config |
| `unknown field(s) 'refrence'` | Typo in a dataset key | Allowed keys: `id`, `input`, `reference`, `metadata` |
| `no prediction for id 'x'` (in run errors) | Predictions file lacks that id | Regenerate predictions; check id spelling. The run still exits 0; see [Missing or extra prediction ids](#missing-or-extra-prediction-ids) |
| `N prediction(s) have ids not in the dataset and were ignored` | Predictions file has ids the dataset does not | Remove them or check id spelling. `n` counts scored examples only |
| `runs are not comparable: dataset changed` | Dataset content differs between runs | Re-run the baseline on the new dataset, or compare the right files |
| `metric 'm' version changed` | Metric scoring logic changed | Regenerate the baseline with the new metric version |
| `cannot import module 'my_system'` | Module not on the Python path | Add `python_path: ["."]` (relative to the config) |
| `only N scored examples; bootstrap intervals are unreliable` | Small dataset | Add examples. Treat the intervals as rough |
| `run reference 'abc' is ambiguous` | Prefix matches several runs | Use a longer prefix or the file path |
| `is not an osel run; it looks like …` | `osel compare` or `osel check` was given another tool's results file, or your own scores | Run the `osel import` command it prints, then use the new file |
| `unsupported run schema_version None` or `run file … is not valid JSON` | The file is not an osel run. Releases up to 0.1.0a6 also print this for promptfoo, lm-eval and scores files | Import it first: [promptfoo](howto-promptfoo.md), [lm-eval](howto-lm-eval.md) or [your own scores](compare-scores.md) |
| `unsupported dataset format '.csv'` | Datasets are JSON or JSONL | For a CSV of scores, use [`osel import scores`](compare-scores.md) |
| `unknown field(s) 'score'` | The file holds scores, not a dataset | Use [`osel import scores`](compare-scores.md) |
| `invalid choice: 'agreement'`, `'lighteval'` or `'scores'` | Your osel is older than 0.1.0a7 | `pip install --upgrade --pre osel` |
| `internal error` (exit 3) | A bug in osel | Re-run with `OSEL_DEBUG=1`, remove secrets, and open a bug report |

## Missing or extra prediction ids

A predictions file does not have to match the dataset exactly. A missing id becomes a per-example
error, and an id that is not in the dataset is ignored with a warning. The run still exits 0, so
read `n` and `errors` in the summary: `n` counts the examples that were scored, not the examples in
the dataset.

With a 40-example dataset, 39 predictions and one unknown id `zzz`:

```console
$ osel eval run config.json
Run 20261210T032040Z-c49628e3  (repro47)
  created:  2026-12-10T03:20:40.443739Z   osel 0.1.0a2
  dataset:  data.jsonl  [40 examples, sha256:eab74a0453a091348f3cfff9be375661bd9e084238b780bf3da00b1e18f333a5]

  metric                mean                95% CI      n  errors  better
  exact_match         1.0000      [1.0000, 1.0000]     39       1  higher

  1 example(s) had errors, e.g.:
    - r40: [predict] LookupError: no prediction for id 'r40'

  warnings:
    - 1 prediction(s) have ids not in the dataset and were ignored
    - metric 'exact_match': 1 example(s) could not be scored

Saved run 20261210T032040Z-c49628e3 -> .osel/runs/20261210T032040Z-c49628e3.json
```

`osel check` treats the new failure as a regression and exits 1, because `--max-new-errors`
defaults to 0:

```console
$ osel check --baseline 20261210T032044Z-d80f2831 --current 20261210T032040Z-c49628e3
Compare baseline 20261210T032044Z-d80f2831  ->  current 20261210T032040Z-c49628e3

  metric            baseline   current     delta      n             paired 95% CI  result
  exact_match         1.0000    1.0000   +0.0000     39          [0.0000, 0.0000]  UNCHANGED
  exact_match: failed examples 0 -> 1; compared on the 39 scored in both runs (each run's own mean: 1.0000 over 40 -> 1.0000 over 39)

CHECK FAILED: 1 regression(s)
  - exact_match: 1 more example(s) failed than in baseline (0 -> 1; allowed 0)
```

Pass `--max-new-errors 1` to allow one extra failure, or fix the predictions file.
