# Workshop: "Is it really better?" Comparing and gating model evaluations with osel

A free, self-contained **90-minute hands-on workshop**. You can run it without us at a meetup, a
university lab, a bootcamp or a company lunch-and-learn. Participants work in Colab (or any
Jupyter). All data is small and synthetic, generated inside the notebooks, so nothing needs an
API key, a GPU or a dataset download.

| File | What it is |
|---|---|
| [`slides.md`](slides.md) | 26 slides in Markdown for [Marp](https://marp.app), with speaker notes |
| [`facilitator-guide.md`](facilitator-guide.md) | Run sheet, expected answers, common questions and misconceptions, troubleshooting, exit quiz with answers |
| [`exercises/`](exercises/) | Three exercise notebooks, each with a separate solution notebook |
| [`tools/build_notebooks.py`](tools/build_notebooks.py) | Regenerates the notebooks (for maintainers) |

## Audience

Developers, ML engineers, data scientists and students who already evaluate models or prompts
(or are about to) and report a single accuracy number. No statistics background is assumed beyond
"a 95% interval is a range of plausible values".

By the end, participants can:

1. Explain why two models scored on the **same** questions must be compared **paired**, and why
   overlapping per-model intervals do not show that two models are equal.
2. Read an `osel compare --paired-method auto` result: flipped questions, exact paired interval,
   McNemar p-value.
3. Use `osel power` to find the smallest gap a benchmark can detect, and how many questions a
   given gap needs.
4. Add an `osel check` regression gate to CI that blocks real regressions but not noise, and import
   lm-evaluation-harness (or promptfoo) per-sample results.

## Prerequisites

- **Participants:** a laptop with a browser and a Google account for Colab, *or* Python 3.10+ with
  Jupyter. Basic Python (reading code, editing a variable). No install before the session.
- **Facilitator:** has run all three exercise notebooks once (about 10 minutes in total) and read
  the [facilitator guide](facilitator-guide.md).

## Agenda (90 minutes)

| Time | Minutes | Block | Material |
|---|---|---|---|
| 0:00 | 10 | Welcome, open Colab, run the setup cells | Slides 1-5 |
| 0:10 | 10 | Talk: one number is not enough; paired comparisons | Slides 6-11 |
| 0:20 | 20 | **Exercise 1**: is model B really better than A? | `01-is-b-really-better` |
| 0:40 | 5 | Debrief; talk: power | Slides 12-16 |
| 0:45 | 15 | **Exercise 2**: how many questions do I need? | `02-how-many-questions` |
| 1:00 | 5 | Debrief; talk: regression gates in CI | Slides 17-21 |
| 1:05 | 20 | **Exercise 3**: gate a prompt change in CI, import lm-eval results | `03-gate-a-prompt-change-in-ci` |
| 1:25 | 5 | Wrap-up, exit quiz, optional feedback | Slides 22-26 |

## Colab links

| Exercise | Notebook | Solutions |
|---|---|---|
| 1. Is model B really better than A? (paired vs unpaired) | [Open in Colab](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/01-is-b-really-better.ipynb) | [Open in Colab](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/01-is-b-really-better-solution.ipynb) |
| 2. How many questions do I need? (`osel power`) | [Open in Colab](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/02-how-many-questions.ipynb) | [Open in Colab](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/02-how-many-questions-solution.ipynb) |
| 3. Gate a prompt change in CI (`osel check`, lm-eval import) | [Open in Colab](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/03-gate-a-prompt-change-in-ci.ipynb) | [Open in Colab](https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/03-gate-a-prompt-change-in-ci-solution.ipynb) |

To pin the material for a course or a recurring event, replace `main` in a link with a release
tag. The notebooks are committed **with their outputs**, so participants who cannot run code can
still follow along on GitHub.

Each notebook's first cell runs `pip install --pre osel` if osel is missing. If the PyPI release
is older than the workshop (it lacks `osel power`), the cell installs the current code from
GitHub instead. After that, everything runs offline.

## Room and setup checklist

**A week before**

- [ ] Run all three exercise notebooks in Colab from the links above. Note the `osel` version the
      setup cell prints.
- [ ] Decide on the format (60, 90 or 180 minutes; see below) and edit the agenda slide.
- [ ] Render the slides: `npx @marp-team/marp-cli slides.md --pdf` (or `--html`), or open
      `slides.md` in VS Code with the Marp extension.
- [ ] If the venue network is unreliable or blocks Colab, ask participants to install locally in
      advance: `pip install --pre osel jupyter`, then download the `exercises/` folder.

**On the day**

- [ ] Projector, with the slides and one notebook open in separate tabs.
- [ ] Wi-Fi details on the board, plus a short link to this page.
- [ ] Power strips. Colab runs on laptops for 90 minutes on battery, but local Jupyter may not.
- [ ] Seat people in pairs. The "discuss with your neighbour" prompts work best in pairs, and a
      pair can share one laptop.
- [ ] Optional: print the exit quiz (in the facilitator guide), one per person.

**During exercises**

- Walk around. The most common blocker is skipping the setup cell. Have people run
  *Runtime > Run all*, then work through the TODO cells.
- Hand out the solution link only after the debrief, or to anyone who finishes early.

## Adapting the length

### 60 minutes

| Minutes | Block |
|---|---|
| 8 | Intro and setup (slides 1-5) |
| 7 | Paired comparisons (slides 6-11) |
| 20 | Exercise 1 |
| 5 | Power: show slides 12-16 and run `osel power` live from Exercise 2, section 1. Assign the rest of Exercise 2 as homework |
| 15 | Exercise 3, sections 1-4 only (skip the lm-eval import) |
| 5 | Wrap-up and exit quiz |

### 180 minutes (half day)

Use the 90-minute plan, then add:

| Minutes | Block |
|---|---|
| 10 | Break after Exercise 2 |
| 30 | Exercise 3 in full, including the lm-eval import and the reversed-checkpoint question |
| 30 | Several metrics at once: sections 6-8 of the class notebook [*Is my model really better?*](../examples/notebooks/is-my-model-really-better.ipynb) (Holm correction, assumptions) |
| 40 | **Bring your own runs.** In pairs, import two of your own lm-eval `--log_samples` files or promptfoo `-o results.json` files (or use `examples/reference/` in the repository), compare them, and run `osel power --from-runs`. Each pair reports one finding |
| 10 | Repeated runs and run-to-run noise: demo `osel compare-repeated` (see the statistics guide) |

## Feedback (optional)

osel has no telemetry. If participants got osel working, they can say so in the 30-second
["I ran osel" check-in](https://github.com/orridian/osel/issues/new?template=i_ran_osel.yml): a public GitHub issue form with two required multiple-choice
questions and no personal data asked for. Longer feedback on the workshop, or a note that you ran
or adapted it, is welcome in [GitHub Discussions](https://github.com/orridian/osel/discussions). Please do not post personal data or
anything confidential. The workshop collects no participant data, and there is no sign-up form.

## License

The workshop material is part of the osel repository and is under the same license
([LICENSE](../LICENSE)). You may run, adapt and translate it freely; please keep a link back to
the repository.
