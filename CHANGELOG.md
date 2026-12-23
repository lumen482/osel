# Changelog

All notable user-visible changes are recorded here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: see [policies/release.md](policies/release.md).

## [Unreleased]

### Added
- `osel run list` now prints each run's ID, creation date and name (oldest first, existing order); a run file that cannot be read is listed with its ID and `(unreadable)` instead of crashing the listing (#25).

### Fixed
- YAML config parse errors explain that indentation must use spaces when a line is indented with a tab.

### Docs
- **Evaluation config** lists every built-in metric, and **Metrics** has a `regex_match` example (#106).

## [0.1.0a7] — 2026-12-23

### Added
- New docs page **Is this difference real?**: a calculator that runs in the browser, with no install. Enter four paired counts or paste two 0/1 columns to get the paired difference, Newcombe 95% interval, exact McNemar p-value and a plain-language verdict. Tests compare its numbers with `vendor/osel_paired.py`.
- `osel import deepeval RESULTS.json` and `osel.import_deepeval(...)`: turn a DeepEval test run (`test_run_<timestamp>.json` from `DEEPEVAL_RESULTS_FOLDER`, `.deepeval/.latest_run_full.json` or `.deepeval/.latest_test_run.json`), or the `EvaluationResult` returned by `deepeval.evaluate(...)`, into an osel run with per-case `pass` plus each metric's score and `<metric> [pass]`, so two DeepEval runs can be compared case by case with exact McNemar statistics. No Confident AI account needed. Cases are paired by name plus a hash of their fixed inputs (for conversations, the user turns); cases with no fixed inputs are refused. Errored metrics are per-case errors, not zeros. Scores are higher-is-better unless `--lower-is-better METRIC` is given; `--higher-is-better METRIC` states the direction for metrics whose pass rule is not a plain threshold. For metrics not named either way, a direction contradicted by DeepEval's own verdicts is refused, listing every such metric at once. New guide **Compare two DeepEval runs**.
- `osel agreement A B` and `osel.agreement.agreement(...)`: how well an LLM judge agrees with human labels (or any two raters), from run records or label files keyed by example ID. Reports raw agreement (Wilson interval), Cohen's kappa with a seeded bootstrap interval and the confusion matrix; for 1-5 style scores also quadratic-weighted kappa, Spearman, Pearson and the mean difference; with `--reference` the judge's sensitivity, specificity, PPV and NPV (Wilson intervals). Warns about small samples, rare labels, the kappa paradox (one dominant label), rater bias, unevenly spaced score levels and IDs missing on one side; withholds a bootstrap interval when the statistic is undefined on more than 5% of resamples and marks it unreliable below that. Duplicate or missing IDs (including repeated JSON keys) are rejected. New `osel.stats` functions `cohen_kappa`, `confusion_matrix`, `kappa_weights`, `pearson`, `spearman`, `average_ranks`, `paired_bootstrap_ci`, `two_by_two`. Every statistic is cross-checked against scikit-learn, SciPy and statsmodels reference values stored in the tests. New docs page **Is your LLM judge reliable?** with a worked example (`examples/judge-agreement/`).
- `osel import lighteval DETAILS_FILE` and `osel.import_lighteval(...)`: turn a Hugging Face lighteval `--save-details` file (`details_<task>_<timestamp>.parquet`) into an osel run with lighteval's own per-sample scores, so two lighteval runs can be compared document by document with exact McNemar statistics. Reads all three layouts lighteval has written: `doc`/`metric` columns (0.11 and later), flat typed columns (0.8 to 0.10), and flat columns with every cell stored as a string (0.4 to 0.7, and 0.3 as a fallback; parsed with `ast.literal_eval`, never `eval`, after a 100,000-character per-cell limit, with types checked at every level). Examples are paired by `doc.id` (0.11 and later) or a hash of the document content (older files), never by row order. If `doc.id` repeats across splits, osel falls back to the content hash with a warning. Duplicate documents, mixed tasks, unreadable string cells and non-numeric metrics are refused, and several samples per document give a warning. Parquet needs the new optional extra `osel[lighteval]` (pyarrow). A JSON Lines export works without it. New guide **Compare two lighteval runs**.
- `osel import scores FILE` and `osel.import_scores(...)`: turn a CSV, TSV, JSON Lines or JSON file with one row per question, written by your own script, into an osel run. gzip-compressed files are read directly, up to 64 MiB, 500,000 lines or 1,000,000 JSON objects decompressed. `--id` and `--score` name the columns (default `id` and `score`; dotted paths such as `metrics.recall` reach into nested JSON), `--rows` names the key that holds the rows of a JSON object, `--where COLUMN=VALUE` keeps one variant, several `--score` columns give several metrics, and `--lower-is-better` marks errors, costs and latencies. The command states what it assumed: format, columns, rows and unscored rows. Scores are taken as given: `true`/`false` and `pass`/`fail` become 1/0 only if the whole column uses those words, and an empty cell is an unscored example, never 0. Rows are paired by id, never by order, and ids that are just row numbers get a warning. So do a column where every score is the same and a column named like a cost or latency that is imported as higher is better. A missing id column, duplicate ids, non-finite numbers and empty files are refused. **Compare two files of scores** now uses this command.
- `workshop/`: a reusable 90-minute hands-on workshop kit (Marp slides with speaker notes, three Colab-ready exercise notebooks with separate solutions, facilitator guide with misconceptions and an exit quiz; 60- and 180-minute variants). New docs page **Workshop**.
- `osel report RUN --format csv` prints one row per example (`id`, one column per metric with empty cells when unscored, and `errors` count) (#105, by @takaokensei).

### Docs
- New page **Example projects** and three small offline projects to copy (synthetic data): `examples/pytest-regression-gate/` (pytest fails only on a drop larger than luck explains), `examples/choose-a-judge/` (two LLM judge prompts against the same human labels; needs 0.1.0a7) and `examples/plan-before-spending/` (from a pilot to a question count to a decision). Tests check every output shown in their READMEs.
- New page **Compare two files of scores**: a short script (`examples/compare-scores/`) that compares the scores your own script wrote, from CSV or JSONL, with no dataset or config. New page **Is my prompt better? 42 of 50 against 38**.
- The lm-eval guide has a GitHub Actions regression check you can copy (by @olaf6630).
- Page titles, descriptions and link previews for the docs and website, the docs sitemap is listed in the website's sitemap index, and **Troubleshooting** covers the errors you get when a results file is passed straight to `osel compare`.

### Changed
- `osel compare` and `osel check` recognise a promptfoo, lm-eval, DeepEval, lighteval or scores file given in place of a run and print the `osel import` command for it, instead of `unsupported run schema_version None` or `is not valid JSON: Extra data`. Any other JSON file that is not a run gets a plain message and a link to the guide. Nothing is imported automatically and the exit code is still 2.

### Fixed
- **`osel compare` and `osel check` could report the wrong direction when some examples failed in only one run.** The delta, the IMPROVED/DEGRADED label and the tolerance rule compared each run's own mean, while the interval used only the examples scored in both. A run could be called improved, and pass `osel check`, although it was worse on every example that changed. All of them now use the examples scored in both runs, with a warning when the scored examples differ. If no example was scored in both, the result is unknown and `osel check` fails. **Results are unchanged when both runs scored the same examples.** If some examples failed in only one of your runs, compare them again: some checks that passed will now fail, and some that failed can now pass, because a difference that came only from examples the other run did not score no longer counts. New `--json` fields: `scored_sets_differ`, `paired_baseline_mean`, `paired_current_mean`.
- `osel report`, `osel eval run` and every `osel import` command no longer replace their own input when `--output` names it (the run, config, dataset, predictions or results file, under any spelling or link). They stop with exit code 2 before doing any work and leave the file untouched. Overwriting any other existing file works as before.
- On Windows, saving a run over an existing file no longer fails with an internal error (exit 3) when another program has the file open for a moment: osel waits up to about 2 seconds, then reports a clear error with exit code 2. The old file is kept. Two osel processes saving to the same path no longer share a temporary file, which could corrupt the result.
- `osel compare` and `osel check` text output with `--paired-method auto` labelled flips the wrong way round for 0/1 metrics where lower is better: an improvement from 1 to 0 was counted as "worse". Only the label changes; counts, intervals, p-values and `--json` are the same.
- `osel compare` and `osel check` now warn when both sides resolve to the same run; exit codes are unchanged (#103, by @prascli).
- JSON Lines files (lm-eval samples, lighteval details, `osel agreement` labels, datasets, predictions) are split on newlines only, so records containing raw U+2028, U+2029 or U+0085 inside strings (as lm-eval writes with `ensure_ascii=False`) are no longer refused as invalid JSON; line numbers in errors are unchanged.
- Integers over 4300 digits and very deeply nested JSON in any input file are refused with exit code 2 instead of an internal error (exit 3).
- Unpaired surrogate escapes (e.g. `"\ud800"`) in inputs that osel hashes are refused with exit code 2 instead of an internal error; hashes of valid data are unchanged.
- Docs, class notebook and docstrings described the exact McNemar null as `min(b, c) ~ Binomial(b + c, 1/2)`; it is `b` that is binomial, and the p-value doubles the smaller tail. The computed p-values were always correct.

## [0.1.0a6] — 2026-12-22

### Added
- `vendor/osel_paired.py`: a single-file, standard-library-only (Python 3.9+) MIT reference implementation of osel's paired statistics (exact McNemar, Newcombe paired interval, Wilson, Holm, seeded paired bootstrap, McNemar power) for projects that prefer copying one file to adding a dependency. Tests check it gives exactly the same numbers as osel. New docs page **Copy one file instead of adding a dependency**.
- `osel power` and `osel.stats.mcnemar_power` / `min_detectable_difference` / `questions_needed`: exact power of the McNemar test, so you can see how big a pass/fail gap a benchmark can resolve (e.g. HumanEval at 15% disagreement: 8.7 points). New docs page **Power**.
- `osel import promptfoo RESULTS.json` and `osel.import_promptfoo(...)`: turn one (prompt, provider) column of a promptfoo `eval -o results.json` file (results format versions 2 and 3) into an osel run with per-test `pass`, `score` and named assertion metrics, so two promptfoo evals can be compared test by test with exact McNemar statistics. Tests are paired by `testIdx` plus a hash of their vars; `--prompt`/`--provider`/`--column` pick a column. New guide **Compare two promptfoo runs**.

### Docs
- New 45-minute class notebook `examples/notebooks/is-my-model-really-better.ipynb` (paired tests, McNemar, power on small benchmarks, Holm; Colab-ready) and an instructor guide, **Teaching** (`docs/teaching.md`).

## [0.1.0a5] — 2026-12-21

### Added
- `osel import lm-eval SAMPLES.jsonl` and `osel.import_lm_eval(...)`: turn an lm-evaluation-harness `--log_samples` file into an osel run, using lm-eval's own per-sample scores (no re-scoring), so two lm-eval runs can be compared with osel's paired statistics. Dataset identity comes from lm-eval's `doc_hash`/`target_hash`, not the prompt (#80).
- `osel check --require-ci --p-adjust holm` optionally corrects for multiple metrics and reports missing p-values (#77).

### Docs
- New page **Leaderboard ties**: for 27 public benchmarks, which models are statistically tied with #1 (14 of 27 have at least one), from `research/leaderboard-audit/tied_groups.py` (#107).

## [0.1.0a4] — 2026-12-20

### Added
- `osel compare-repeated --baseline RUN... --current RUN...` and `osel.compare_repeated(...)`: compare several runs per side on the same dataset. Reports the paired interval of per-example averaged scores and splits the standard error into run-to-run (prediction) and data noise (Wang, arXiv 2512.21326).
- `osel run list --json` prints a machine-readable array of stored runs (`run_id`, `created_at`, `name`, `path`), oldest first; an empty store prints `[]` (#26).
- `osel eval run --quiet` prints only the saved-run line; the run record and exit code are unchanged (#2).
- `regex_match` built-in metric: 1 if the prediction fully matches the reference regex; an invalid pattern is a metric error (#3).

## [0.1.0a3] — 2026-12-13

### Added
- GitLab CI example in `docs/ci-integration.md` (#52).
- `--paired-method auto` for `osel compare` and `osel check` (and `compare_runs(..., paired_method="auto")`): pass/fail metrics get an exact paired interval (Newcombe score interval) and an exact McNemar p-value instead of the bootstrap, which is too narrow on small eval sets. Comparison output gains `paired_method`, `discordant_b`, `discordant_c` and `mcnemar_p`. The default is unchanged (`bootstrap`); a warning suggests `auto` when a metric is pass/fail.

## [0.1.0a2] — 2026-12-10

### Added
- JSON Schema for run records: `schemas/run-record-v1.schema.json`, tested against file-based and in-memory runs.
- `osel.evaluate(examples, predict=... | predictions=..., metrics=[...])`: in-memory evaluation with no dataset, predictions or config files. It returns the same `RunRecord` as the CLI, with the same dataset identity, so in-memory and file runs are comparable. Also `osel.dataset_from_records`.
- `find_regressions` and `config_from_mapping` are exported from the top-level `osel` package (#27).
- Run records now include `environment.dependencies` (installed PyYAML version). This is metadata only; it does not pin or lock anything.

### Changed
- Package metadata: documentation URL points at the live docs (#24); added Source and Changelog links, Python-version and OS classifiers, and more specific keywords.
- Install docs, quickstart, README and known limitations now say osel is on PyPI.
- `osel check --help` describes `--baseline`, `--current` and `--missing-baseline`.

### Fixed
- `compare_runs` (and so `osel compare` / `osel check`) refuses run records containing NaN or infinite scores, which could appear in hand-edited or corrupted run files. Before, a NaN made the paired statistics NaN and could silently hide a regression under `--require-ci`. Exit code 2.
- `--require-ci` no longer treats a zero-width paired interval as statistical evidence. With one paired example, or with identical non-zero differences on too few examples (sign test: fewer than 6 at 95%), `ci_excludes_zero` is now `null` with an explanation (`ci_note`). Identical differences on enough examples still count.

### Added
- `osel report --format markdown` prints a Markdown report (heading with the run name and ID, dataset line, metric table, warnings as bullets) for pasting into a pull request or issue.
- Text comparisons show the number of paired examples for each metric.
- Comparisons now carry `warnings`, shown by `osel compare` and `osel check` and included in their JSON: small paired samples (< 30), uninformative intervals, and the higher chance of a false alarm when several metrics are compared.

## [0.1.0a1] — 2026-11-24 (first public alpha)

### Added
- Dataset schema v1 (`id`, `input`, optional `reference`, `metadata`) with row-level validation errors.
- JSON/JSONL dataset loader with explicit encoding and content-derived dataset identity.
- Metric interface plus built-in metrics: `exact_match`, `contains`, `token_f1`, `abs_error`. Custom metrics load via `module:attr`.
- Evaluation runner using a predictions file or a Python callable. Per-example exceptions are recorded safely.
- Run records with environment metadata and secret redaction; local run store in `.osel/runs/`.
- Comparison engine with compatibility checks, and a statistical layer (seeded bootstrap CIs, paired differences).
- CLI: `osel dataset validate`, `osel eval run`, `osel run show`, `osel compare`, `osel report`, `osel check`.
- Stable exit codes: 0 ok, 1 regression, 2 invalid input, 3 internal error.
- Composite GitHub Action for CI regression checks.
- `osel check --max-new-errors N`: an increase in failed examples is now a regression (default: any increase).

### Fixed (launch audit)
- `osel check` passed when the current system failed on some or all examples, because means only cover scored examples. New failures and "no scored examples" are now regressions.
- Secret redaction no longer hides ordinary config keys such as `author` or `max_tokens`. It matches whole words (`token`, `password`, `apiKey`, …) and recognizes more token formats.
- Runs no longer crash at save time when a system returns a non-JSON value (e.g. a set). The value is stored as text and a warning is added.
- The GitHub Action passes inputs through environment variables instead of interpolating them into shell scripts.
- `osel run show latest` and `osel run list` order runs by creation time (microseconds), not run ID. Previously two runs in the same second could be returned in the wrong order.

### Added (launch preparation)
- Docs: installation and upgrading, known limitations; prominent "configs execute code, no sandbox" warnings.
- Three tested technical demonstrations in `examples/demos/` (reproducibility, regression detection, statistical uncertainty).
- GitHub Pages deployment for the website and docs; all GitHub Actions pinned to commit SHAs; PyPI publishing gated behind a repository variable; alpha versions published as pre-releases.
- `scripts/launch_audit.py` and `scripts/set_identity.py`.
