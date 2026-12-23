# Workshop: run a 90-minute hands-on session

"Is it really better? Comparing and gating model evaluations with osel" is a free workshop kit
that anyone can run without us: a meetup organizer, a teaching assistant, a bootcamp, or a team
running a lunch-and-learn. Participants work in Colab or any Jupyter install. The data is small
and synthetic and is generated inside the notebooks, so no API keys, GPUs or downloads are needed.

**Start here:** [workshop/README.md](https://github.com/orridian/osel/blob/main/workshop/README.md)
(audience, agenda, room checklist, 60- and 180-minute versions).

## What is in the kit

| Material | Link |
|---|---|
| Slides (26, Markdown for [Marp](https://marp.app), with speaker notes) | [slides.md](https://github.com/orridian/osel/blob/main/workshop/slides.md) |
| Facilitator guide: run sheet, expected answers, common misconceptions, troubleshooting, exit quiz | [facilitator-guide.md](https://github.com/orridian/osel/blob/main/workshop/facilitator-guide.md) |
| Exercise notebooks and separate solutions | [exercises/](https://github.com/orridian/osel/tree/main/workshop/exercises) |

## The three exercises

| # | Exercise | osel features | Colab |
|---|---|---|---|
| 1 | Is model B really better than A? Unpaired vs paired comparison on a 300-question benchmark | `osel eval run`, `osel compare --paired-method auto`, `osel.stats` | [exercise](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/01-is-b-really-better.ipynb) · [solution](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/01-is-b-really-better-solution.ipynb) |
| 2 | How many questions do I need? | `osel power`, `--from-runs`, `osel.stats.mcnemar_power` | [exercise](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/02-how-many-questions.ipynb) · [solution](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/02-how-many-questions-solution.ipynb) |
| 3 | Gate a prompt change in CI, and import lm-evaluation-harness results | `osel check --require-ci --paired-method auto`, GitHub Actions, `osel import lm-eval` | [exercise](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/03-gate-a-prompt-change-in-ci.ipynb) · [solution](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/03-gate-a-prompt-change-in-ci-solution.ipynb) |

The notebooks are committed with their outputs, and every number in the slides and the
facilitator guide is copied from those outputs.

## Related

- The 45-minute class notebook for university courses: [Teaching](teaching.md).
- Background for facilitators: [Comparing runs & statistics](statistics.md),
  [Power](power.md), [CI integration](ci-integration.md).

## Feedback

Feedback is optional. If osel worked for you, the 30-second
["I ran osel" check-in](https://github.com/orridian/osel/issues/new?template=i_ran_osel.yml) (a public GitHub issue form, no personal data asked for) is the only
usage signal the project gets, because osel has no telemetry. Workshop feedback is welcome in
[GitHub Discussions](https://github.com/orridian/osel/discussions). Please do not post personal data. The workshop does not collect any
participant data.
