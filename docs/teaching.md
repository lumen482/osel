---
title: "Teach model comparison: a 45-minute class notebook"
description: "A free class notebook on comparing two models: paired tests, McNemar, statistical power and multiple comparisons. Runs in Colab."
---

# Teaching: "Is my model really better?"

A free, self-contained 45-minute class notebook for university ML/NLP courses. It runs in
Colab or any Jupyter install, needs only the Python standard library and `osel` (matplotlib
is optional), and every simulation is seeded so the whole class sees the same numbers.

[Open in Colab](https://colab.research.google.com/github/orridian/osel/blob/main/examples/notebooks/is-my-model-really-better.ipynb)
· [View on GitHub](https://github.com/orridian/osel/blob/main/examples/notebooks/is-my-model-really-better.ipynb)

The Colab link pattern is
`https://colab.research.google.com/github/orridian/osel/blob/main/<path-to-notebook>`; replace
`main` with a tag (for example `v0.1.0a7`) to pin a version for a semester.

## Learning goals

By the end, students can:

1. Explain why overlapping per-model confidence intervals do not show two models are equal.
2. Run and interpret an exact McNemar test and a paired interval for an accuracy difference.
3. Use the flipped (discordant) questions to judge how strong a difference is.
4. Estimate by simulation how often a benchmark of a given size detects a real gap (power).
5. Correct for several comparisons with Holm's procedure.
6. State the assumptions behind these methods and when they fail.

## Suggested timing (45 minutes)

| Section | Minutes |
|---|---|
| 1. Two models, 72% vs 69% | 5 |
| 2. Unpaired vs paired | 8 |
| 3. Exact McNemar and paired interval | 10 |
| 4. Flipped questions | 5 |
| 5. Small benchmarks and power | 8 |
| 6. Several metrics and Holm | 5 |
| 8. Assumptions | 4 |
| 7. Exercises | homework or lab |

## Notes for instructors

- The full notebook executes in a few seconds; the first cell installs `osel` from PyPI.
- Exercise solutions are in collapsed code cells directly below each exercise.
- Prerequisites: binomial distribution and the idea of a confidence interval.
- Section 5 is the most discussion-worthy: on a HumanEval-sized benchmark (164 problems) a
  true 5-point improvement is detected only about a quarter of the time.
- For a longer hands-on session (meetups, bootcamps, company workshops), see the 90-minute
  [Workshop](workshop.md) kit: slides, three exercise notebooks with solutions, and a facilitator guide.
- To go further with real runs, see [Compare two lm-evaluation-harness runs](howto-lm-eval.md)
  and [Comparing runs & statistics](statistics.md).
