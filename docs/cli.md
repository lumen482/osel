# CLI reference

Global options: `--store DIR` (run store, default `.osel/runs`) · `--version` · `--help`.

| Command | Description | Key options |
|---|---|---|
| `osel dataset validate PATH` | Validate a dataset; prints identity | `--encoding`, `--json` |
| `osel eval run CONFIG` | Run an evaluation; saves it to the store | `--output/-o FILE`, `--name`, `--json`, `--quiet` |
| `osel run show RUN` | Show a run summary | `--json` |
| `osel run list [--json]` | List stored run IDs (oldest first), or a machine-readable run list | `--json` |
| `osel compare BASELINE CURRENT` | Compare two runs | `--allow-incompatible`, `--paired-method bootstrap\|auto`, `--json` |
| `osel report RUN` | Export a report | `--format json\|text\|markdown`, `--full`, `--output/-o` |
| `osel check --baseline B --current C` | Regression gate | `--tolerance`, `--max-drop M=X`, `--max-new-errors N`, `--require-ci`, `--paired-method bootstrap\|auto`, `--missing-baseline fail\|warn`, `--json` |

`RUN`, `BASELINE` and `CURRENT` accept a file path, a full run ID, a unique run-ID prefix, or `latest`.

`osel eval run CONFIG --quiet` prints only `Saved run <id> -> <path>` — no results table and no "Also written to" line — while still saving the run and returning the same exit code. `--quiet` takes precedence over `--json` for this command.

`osel report RUN --format markdown` prints a Markdown report for pasting into a pull request or issue: a heading with the run name and ID, a line with the dataset identity and example count, a table (`metric | mean | 95% CI | n | errors`), and warnings as a bullet list.

`osel run list --json` prints a JSON array, oldest run first, of objects with `run_id`, `created_at`, `name`, and `path` (the run file in the store). An empty store prints `[]`. The text form is unchanged: one run ID per line, or a "No runs stored" message.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success / check passed |
| 1 | Regression detected (`check` only) |
| 2 | Invalid input (dataset, config, run file, arguments, incompatible runs) |
| 3 | Internal error — a bug in osel. Set `OSEL_DEBUG=1` to print a traceback, remove any secrets, and report it |

Text output always spells statuses out (`VALID`, `DEGRADED`, `CHECK FAILED`) and never relies on colour.
