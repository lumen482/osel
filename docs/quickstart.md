---
title: "Quick start: compare two evaluation runs in a few commands"
description: "Install osel, run the bundled example, compare two runs with a paired confidence interval and fail a build on a regression."
---

# Quick start

!!! danger "Configs can run code — only run configs you trust"
    An osel config can name a Python function (`system:`) or a custom metric, and osel **imports and runs that code with your permissions**. osel has **no sandbox**. Treat running someone else's config like running their script. Don't run configs from strangers, and don't run untrusted configs in CI jobs that have access to secrets.

## Install

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install osel
osel --version
```

## Run the example

```bash
git clone https://github.com/orridian/osel.git
cd osel/examples/quickstart
osel dataset validate data.jsonl
```

```text
VALID: data.jsonl: 10 examples, identity sha256:d989320b...
```

Run the baseline (model v1) and the candidate (model v2):

```bash
osel eval run config.yaml --output baseline.json
osel eval run config_v2.yaml --output current.json
```

Each run prints a table: mean, confidence interval, number of examples scored, number of errors, and whether higher or lower is better. Each run is also saved under `.osel/runs/`.

Compare them:

```bash
osel compare baseline.json current.json
```

```text
  metric            baseline   current     delta      n             paired 95% CI  result
  exact_match         0.8000    0.6000   -0.2000     10         [-0.5000, 0.0000]  DEGRADED (CI includes 0)
  token_f1            0.8000    0.7333   -0.0667     10         [-0.1342, 0.0000]  DEGRADED (CI includes 0)

  warnings:
    - metric 'exact_match': only 10 paired examples; bootstrap intervals are unreliable below 30
    - metric 'token_f1': only 10 paired examples; bootstrap intervals are unreliable below 30
    - 2 metrics compared, each at 95% confidence: if nothing really changed, the chance that at least one interval excludes 0 by noise alone is about 9.8% (if metrics were independent; up to 10.0% otherwise). Decide on one primary metric in advance.
```

The `n` column counts examples scored in both runs for each metric. "CI includes 0" means that with only 10 examples, this drop can't be distinguished from noise at 95% confidence. Use more examples for real decisions. The warnings say the same thing, and remind you that checking two metrics at once makes a false alarm more likely. See [statistics](statistics.md).

Gate it like CI would:

```bash
osel check --baseline baseline.json --current current.json
echo $?    # 1 = regression detected
# PowerShell: Write-Output $LASTEXITCODE
osel check --baseline baseline.json --current current.json --tolerance 0.25
echo $?    # 0 = within tolerance
# PowerShell: Write-Output $LASTEXITCODE
```

`$?` holds the exit code in bash and zsh. In PowerShell, `$?` is `True` or `False`, so read `$LASTEXITCODE` instead, as the comments show.

By default `osel check` fails on *any* drop in a mean, even one that is within noise. To fail only when the paired interval also excludes 0, add `--require-ci`. On this 10-example dataset that passes, because the drop can't be told apart from noise:

```bash
osel check --baseline baseline.json --current current.json --require-ci
echo $?    # 0
# PowerShell: Write-Output $LASTEXITCODE
```

## Use your own data

Already have a score per question from your own script? You can skip the dataset and config: see
[Compare two files of scores](compare-scores.md). To let osel do the scoring:

1. Write a JSONL dataset: `{"id": "...", "input": ..., "reference": ...}` per line ([schema](dataset-schema.md)).
2. Produce predictions as `{"id": "...", "output": ...}` per line, **or** point `system:` at a Python function ([config](config.md)).
3. `osel eval run your-config.yaml`.

## It worked?

Tell us in 30 seconds with the [I ran osel](https://github.com/orridian/osel/issues/new?template=i_ran_osel.yml)
check-in. osel has no telemetry, so this is the only way we learn that it helped someone. It is optional and public.
