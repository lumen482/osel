# Changelog

All notable user-visible changes are recorded here. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: see [policies/release.md](policies/release.md).

## [Unreleased]

### Added
- `osel run list --json` prints a machine-readable array of stored runs (`run_id`, `created_at`, `name`, `path`), oldest first; an empty store prints `[]` (#26).
- `osel eval run --quiet` prints only the saved-run line; the run record and exit code are unchanged (#2).
- `regex_match` built-in metric: 1 if the prediction fully matches the reference regex; an invalid pattern is a metric error (#3).
- `osel run list` now prints each run's ID, creation date and name (oldest first, existing order); a run file that cannot be read is listed with its ID and `(unreadable)` instead of crashing the listing (#25).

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
