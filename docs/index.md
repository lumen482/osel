---
title: "Is the new model or prompt really better?"
description: "Compare two evaluation runs question by question: paired confidence intervals, exact McNemar tests and CI regression checks. Runs locally on JSON files."
---

# OSEL documentation

`osel` lets you **define** an evaluation, **run** it, **preserve** exactly what produced the result, **compare** it with a baseline, and **reproduce or inspect** it later.

!!! note "Status"
    Alpha (`0.1.0a7`). The CLI and file formats may change before 1.0. Every change is listed in the changelog.

**Already have results?** Go straight to the page for your files:

| I have… | Read |
|---|---|
| Two CSV or JSONL files of scores from my own script | [Compare two files of scores](compare-scores.md) |
| Two promptfoo result files, or one file with two prompts | [Compare two promptfoo runs](howto-promptfoo.md) |
| Two lm-evaluation-harness sample files | [Compare two lm-eval runs](howto-lm-eval.md) |
| Only the totals, such as 42 of 50 against 38 of 50 | [Is my prompt better?](is-my-prompt-better.md) |

| I want to… | Read |
|---|---|
| Install or upgrade | [Installation](installation.md) |
| Try it in 2 minutes | [Quick start](quickstart.md) |
| Check whether two pass rates really differ, with no install | [Calculator: is this difference real?](calculator.md) |
| Copy a small working project | [Example projects](example-projects.md) |
| Know what it can't do yet | [Known limitations](known-limitations.md) |
| Understand runs, identity and comparisons | [Concepts](concepts.md) |
| Prepare my data | [Dataset schema](dataset-schema.md) |
| Write a config | [Evaluation config](config.md) |
| Add my own metric | [Metrics](metrics.md) |
| Know what the confidence intervals mean | [Statistics](statistics.md) |
| Block regressions in CI | [CI integration](ci-integration.md) |

**Design principles:** local-first · plain JSON files · no telemetry · refuse misleading comparisons · stable exit codes.
