# Upstream compatibility

`osel import` reads files written by other tools, and those formats change without notice (for
example, promptfoo 0.125 added `repeatGroupId`). A nightly workflow,
[`upstream-compat.yml`](https://github.com/orridian/osel/blob/main/.github/workflows/upstream-compat.yml),
installs the **latest released** version of each tool, has it write a tiny real output file, and
checks that osel still imports it correctly. The aim is to learn about breakage before users do.

## What is tested

Each tool runs a fixed 10-case suite twice, fully offline (no API keys, no model downloads, no model
calls): a baseline run that passes cases 0-7 and a current run that passes 0-4, 8 and 9. For each
file, the tests check that:

- every case becomes exactly one osel example, and example IDs are unique;
- osel's means equal the tool's own summary (promptfoo `stats` and per-prompt `namedScores`;
  lm-eval's `results_<time>.json`);
- the two runs have the same dataset identity and pair case by case: 3 cases lost, 2 gained.

| Tool | How the file is produced | Last verified version |
|---|---|---|
| promptfoo | `npx promptfoo@latest eval` with the `echo` provider (`tests/compat/promptfoo/`) | 0.128.0 |
| lm-evaluation-harness | `lm_eval` CLI with a scripted model on a local JSONL task, `--log_samples` (`tests/compat/lm_eval/`) | 0.4.13 |

Not covered yet: lighteval (writing a details file needs a model backend; no offline way to
produce one cheaply has been set up yet; its importer is tested against fixtures only). Tools whose
importers are still planned will be added when they land.

## Run it locally

The compatibility tests are excluded from the normal `pytest` run (marker `compat`). Install each
upstream tool in a throwaway environment, not in your osel environment:

```bash
# promptfoo (needs Node.js; npx fetches the latest release)
python tests/compat/generate.py promptfoo --out compat-out

# lm-eval, in its own venv
python -m venv /tmp/upstream && /tmp/upstream/bin/pip install lm-eval
python tests/compat/generate.py lm-eval --out compat-out --python /tmp/upstream/bin/python

OSEL_COMPAT_DIR=compat-out pytest -m compat tests/compat -v
```

A tool whose files are missing is skipped; set `OSEL_COMPAT_TOOLS=promptfoo,lm-eval` to make a
missing tool fail instead (as CI does). `--spec 0.124.0` pins an older promptfoo.

## What a failure means

- **Generator step fails**: the upstream tool's CLI, config format or offline behaviour changed (or
  the release is broken). osel itself may be fine; check the log and the upstream changelog.
- **Test step fails**: a new upstream release writes something osel reads differently: rows lost
  or duplicated, a mean that disagrees with the tool's own summary, or runs that no longer pair.
  Users on that release would get wrong or failing imports. Download the `upstream-<tool>`
  artifact from the run, add the file as a fixture, and fix the importer.

The workflow is not a required check; a failure shows as a red scheduled run, which GitHub reports
to the maintainers by email.
