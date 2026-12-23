# osel: is your new model really better, or did it get lucky?

You changed a prompt or a model, and the eval score went from 72% to 75%. Is that an improvement or noise?
**`osel` answers that from the eval results you already have.** It compares two runs question by question, tells you
whether the difference is real, and can fail your CI when it is a real regression.

Works with result files from **promptfoo** and **lm-evaluation-harness**, or any JSONL of predictions. Runs locally: no
account, no API key, no telemetry.

## Try it in one minute

Needs Python 3.10+. This compares two small promptfoo result files from this repository:

```bash
pip install osel
curl -O https://raw.githubusercontent.com/orridian/osel/main/tests/fixtures/promptfoo/results_baseline.json
curl -O https://raw.githubusercontent.com/orridian/osel/main/tests/fixtures/promptfoo/results_current.json
osel import promptfoo results_baseline.json -o a.json
osel import promptfoo results_current.json -o b.json
osel compare a.json b.json --paired-method auto
```

Part of the output:

```text
  metric            baseline   current     delta      n             paired 95% CI  result
  pass                0.7500    0.4000   -0.3500     20        [-0.5645, -0.0630]  DEGRADED
  ...
  pass: exact paired interval (Newcombe score); flips 8 worse, 1 better; McNemar exact p = 0.03906
```

Eight questions got worse and one got better, so this drop is unlikely to be luck.

**Use your own results:** [promptfoo](https://orridian.github.io/osel/docs/howto-promptfoo/) ·
[lm-evaluation-harness](https://orridian.github.io/osel/docs/howto-lm-eval/) ·
[scikit-learn](https://orridian.github.io/osel/docs/howto-sklearn/) ·
[any other project](https://orridian.github.io/osel/docs/howto-existing-project/)

**It worked, or it didn't?** Tell us in 30 seconds: [I ran osel](https://github.com/orridian/osel/issues/new?template=i_ran_osel.yml).
osel has no telemetry, so this is the only way we find out.

## Is your eval set big enough?

Many aren't. Ask before you spend money on a run:

```bash
osel power --questions 164 --disagreement 0.15
```

```text
With 164 questions and 15.0% disagreement, the exact McNemar test detects a gap of 8.7 points or more with 80% power (alpha=0.05). Smaller true gaps will often look like ties.
```

164 questions is the size of HumanEval. [See the same number for 69 benchmarks](https://orridian.github.io/osel/docs/benchmark-power/).

## What you get

- **An honest comparison.** Paired intervals, exact McNemar p-values and the number of questions that flipped each way. If the questions changed between runs, osel refuses to compare them.
- **A CI check.** `osel check --baseline a.json --current b.json --require-ci` exits 1 when the drop is larger than noise explains. There is a [GitHub Action](https://orridian.github.io/osel/docs/ci-integration/).
- **A record of every run.** Plain JSON: dataset identity, config with secrets redacted, metric versions, git commit and per-question scores.
- **No dependency wanted?** Copy [one file](https://orridian.github.io/osel/docs/vendor/) with the same statistics.
- **Teaching this?** There is a [45-minute class notebook](https://orridian.github.io/osel/docs/teaching/) and a [workshop kit](https://orridian.github.io/osel/docs/workshop/).

> **Status: alpha.** Interfaces may change before 1.0. See [known limitations](https://orridian.github.io/osel/docs/known-limitations/).

> ⚠️ **Security:** an osel config can name Python code to run (`system:` and custom metrics), and osel runs it with **no sandbox**. Only run configs you trust. See [the config docs](https://orridian.github.io/osel/docs/config/).

## Commands

| Command | Purpose |
|---|---|
| `osel import promptfoo FILE` / `osel import lm-eval FILE` | Turn another tool's results into an osel run |
| `osel power` | How big a gap your eval set can detect |
| `osel dataset validate FILE` | Validate data and schema |
| `osel eval run CONFIG` | Execute a configured evaluation and store the run |
| `osel run show RUN_ID` / `osel run list` | Inspect stored runs (`.osel/runs/`) |
| `osel compare BASELINE CURRENT` | Compare compatible runs |
| `osel report RUN_ID --format json` | Export a report |
| `osel check --baseline B --current C` | CI-friendly regression check |

Exit codes: `0` ok · `1` regression detected · `2` invalid input · `3` internal error.

## Supported environments

Python 3.10–3.13 on Linux, macOS and Windows (tested in CI). The only runtime dependency is PyYAML.

## Documentation

OSEL (Open Source Engineering Lab) is the flagship initiative of [Orridian](https://orridian.github.io).

Live docs: **https://orridian.github.io/osel/docs/**. Source in [docs/](docs/) (built with MkDocs: `pip install -e ".[docs]" && mkdocs serve`).

New here? Start with the tutorial [Did your model actually improve?](https://orridian.github.io/osel/docs/tutorial-paired-ci/) or the [scikit-learn guide](https://orridian.github.io/osel/docs/howto-sklearn/).

## Project

- About OSEL: [FOUNDING.md](FOUNDING.md) · [MISSION.md](MISSION.md) · [VISION.md](VISION.md) · [ROADMAP.md](ROADMAP.md) · [GOVERNANCE.md](GOVERNANCE.md)
- Contribute: [CONTRIBUTING.md](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md)
- Security: [SECURITY.md](SECURITY.md). Report vulnerabilities privately, never in public issues.
- Policies: [policies/](policies/)
- Cite: [CITATION.cff](CITATION.cff)

## Contributors

Thank you to everyone who has improved OSEL:

- [@henrivalle](https://github.com/henrivalle): scikit-learn how-to guide ([#20](https://github.com/orridian/osel/pull/20)), paired sample counts in `osel compare` ([#21](https://github.com/orridian/osel/pull/21))
- [@MudassarGill](https://github.com/MudassarGill): "Add OSEL to an existing project" guide ([#31](https://github.com/orridian/osel/pull/31))
- [@shengwen0928](https://github.com/shengwen0928): Markdown output for `osel report` ([#33](https://github.com/orridian/osel/pull/33))
- [@Beehtrix](https://github.com/Beehtrix): installation, PowerShell and prediction-id docs ([#58](https://github.com/orridian/osel/pull/58), [#59](https://github.com/orridian/osel/pull/59), [#60](https://github.com/orridian/osel/pull/60))
- [@suirindo](https://github.com/suirindo): tests that the quickstart output in the docs is real ([#57](https://github.com/orridian/osel/pull/57))
- [@Iamgs05](https://github.com/Iamgs05): GitLab CI example ([#61](https://github.com/orridian/osel/pull/61))
- [@lumen482](https://github.com/lumen482): dataset identity tests, `run list --json`, `eval run --quiet`, `regex_match` ([#56](https://github.com/orridian/osel/pull/56), [#63](https://github.com/orridian/osel/pull/63), [#64](https://github.com/orridian/osel/pull/64), [#66](https://github.com/orridian/osel/pull/66))

## Help wanted

osel is small and young, so a single PR makes a visible difference. Open work, sorted by how much context it needs:

- **First contribution (an hour or two):** [good first issues](https://github.com/orridian/osel/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22): Wilson intervals, effect sizes, a "too few flips" warning, Markdown comparison reports, a quickstart translation.
- **Research:** [add a benchmark to the leaderboard audit](https://github.com/orridian/osel/issues?q=is%3Aissue+is%3Aopen+label%3Aresearch). Your result lands in a public table.
- **Integrations:** [an importer for Inspect AI and other tools](https://github.com/orridian/osel/issues?q=is%3Aissue+is%3Aopen+label%3Aintegration).
- **Statistics:** [repeated runs in `osel check`](https://github.com/orridian/osel/issues/78).

Comment on an issue to claim it. **Every PR gets a first review within 48 hours.** Docs, examples and bug reports count as contributions too; see [CONTRIBUTING.md](CONTRIBUTING.md).

## Privacy

`osel` has **no telemetry** and makes no network requests. See [policies/telemetry.md](policies/telemetry.md).

## License

MIT. See [LICENSE](LICENSE).
