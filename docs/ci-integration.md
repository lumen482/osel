---
title: "Fail CI only when an LLM eval drop is larger than the noise"
description: "Block a pull request when an evaluation gets worse by more than the noise. Setup for GitHub Actions, GitLab CI and other systems."
---

# CI integration

## GitHub Actions (composite action)

```yaml
- uses: orridian/osel/integrations/github-action@v0.1.0a7
  with:
    config: evals/config.yaml
    baseline: evals/baseline.json
    max-drop: "exact_match=0.01"
    mode: fail             # fail | warn
    missing-baseline: warn # fail | warn
```

The action writes the check output to the job summary and sets the `exit-code` output.

## Any CI system

```bash
osel eval run evals/config.yaml --output current.json
osel check --baseline evals/baseline.json --current current.json --max-drop exact_match=0.01
```

| Exit code | Meaning | Typical CI handling |
|---|---|---|
| 0 | No regression beyond tolerance | pass |
| 1 | Regression detected | fail (or warn) |
| 2 | Invalid input: missing or bad file, incompatible runs | fail; fix the setup |
| 3 | Internal error in osel | fail; please report the bug |

## GitLab CI

Untested on a real GitLab pipeline so far; it uses the same commands as "Any CI system" above.

```yaml
osel-check:
  image: python:3.12-slim
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH
  script:
    - python -m pip install "osel==0.1.0a7"   # pin the version you tested with
    - osel eval run evals/config.yaml --output current.json
    - osel check --baseline evals/baseline.json --current current.json --max-drop exact_match=0.01
  artifacts:
    when: always
    paths:
      - current.json
```

GitLab fails the job on any non-zero exit, so exit codes 1, 2 and 3 all fail it. To only warn on a regression (exit 1) but still fail on 2 and 3, add `allow_failure: {exit_codes: [1]}` to the job.

Merge requests from forks carry the same risk as fork PRs on GitHub (see below): the pipeline runs code from the fork. By default, GitLab runs fork merge request pipelines in the fork's project, without your project's CI/CD variables. Keep it that way unless you've reviewed the changes before running a pipeline in the parent project, mark secret variables as **Protected** and **Masked**, and don't give this job secrets it doesn't need.

## Pull requests from forks

A PR can change the evaluation config or your system code, and osel will execute it. Run the evaluation workflow with the `pull_request` trigger (no secrets, read-only token), **never** `pull_request_target`, and don't give the job any secrets it doesn't need.

## Failed examples

`check` also fails when more examples fail to produce a score than in the baseline (`max-new-errors`, default 0), because means only cover scored examples.

## Managing the baseline

- Commit `baseline.json` and refresh it **deliberately** in a PR that explains why.
- If the dataset or a metric version changes, `check` exits 2. Regenerate the baseline in the same PR.
- `--missing-baseline warn` is useful for the first PR that introduces evaluation.
