# Facilitator guide

Everything you need to run the workshop without us. Read it once before the session, then run
all three exercise notebooks yourself (about 10 minutes in total).

All numbers below were copied from the executed notebooks in `exercises/`. They are fixed: every
dataset and simulated model is seeded, so participants see the same values.

## Run sheet

| Clock | Do | Say / ask |
|---|---|---|
| 0:00 | Slides 1-5. Put the link to `workshop/README.md` on the board | "Open Exercise 1 in Colab and press *Run all* while I talk." |
| 0:05 | Walk around and check that everyone's first cell printed `osel ... ready` | |
| 0:10 | Slides 6-10 | Poll on slide 6: "Hands up if you'd switch to B." |
| 0:20 | Slide 11. Start a 20-minute timer | "Predict before you run. Fast pairs: write the model C sentence carefully." |
| 0:40 | Slides 12-15 | Ask a pair to explain why A vs C is inconclusive. |
| 0:45 | Slide 16. Start a 15-minute timer | "Write your guesses down first." |
| 1:00 | Slides 17-20 | "How big is your team's eval set?" |
| 1:05 | Slide 21. Start a 20-minute timer | |
| 1:25 | Slides 22-26, exit quiz, feedback | |

If you run behind, cut in this order: Exercise 2 section 5 (simulation), Exercise 3 section 5
(lm-eval import), slide 23.

## Expected answers by exercise

### Exercise 1: Is model B really better than A?

| Quantity | Value |
|---|---|
| Accuracies | A 210/300 = 0.700; B and C 228/300 = 0.760 |
| Wilson 95% intervals | A [0.646, 0.749]; B [0.709, 0.805]: they overlap |
| Unpaired 95% interval for B − A | [−0.011, +0.131]: includes 0 |
| A vs B (paired, `--paired-method auto`) | flips 3 worse, 21 better; McNemar p = 0.000277; paired 95% CI [+0.0280, +0.0926] |
| A vs C (paired) | flips 36 worse, 54 better; McNemar p = 0.0726; paired 95% CI [−0.0021, +0.1216] |

The point: the unpaired view throws away the fact that both models answered the same questions.
The paired view finds strong evidence for B. Model C has the same accuracy as B, but it disagrees
with A on 90 questions instead of 24, so the evidence is inconclusive.

### Exercise 2: How many questions do I need?

| Command / call | Result |
|---|---|
| `osel power --questions 300 --disagreement 0.08` | detects a gap of 4.7 points or more (80% power, alpha 0.05) |
| `osel power --questions 300 --disagreement 0.30` | 9.1 points or more |
| `stats.mcnemar_power(300, 0.30, 0.06)` | 0.435: a true 6-point gap is found less than half the time |
| `min_detectable_difference(N, 0.15)` | N=50: none; 100: 11.0; 164: 8.7; 300: 6.4; 500: 5.0; 1000: 3.5; 2000: 2.5; 5000: 1.6 points |
| `osel power --gap 0.03 --disagreement 0.10` | about 920 paired questions |
| `osel power --gap 0.03 --disagreement 0.20` | about 1800 paired questions |
| `osel power --from-runs a.json b.json` | 24 of 300 differ (R = 8.0%), 4.7 points |
| `osel power --from-runs a.json c.json` | 90 of 300 differ (R = 30.0%), 9.1 points |
| Simulation, 2000 benchmarks (seed 0) | simulated power 0.439 vs exact 0.435 |

Participants' guesses for section 1 are usually far too optimistic. That is the lesson.

### Exercise 3: Gate a prompt change in CI

| Step | Result |
|---|---|
| Accuracies | v1 (baseline) 0.82; reworded 0.81; shortened 0.76 (400 tickets) |
| `osel check` with no options, reworded | CHECK FAILED, exit 1: a 1-point drop with tolerance 0 |
| `osel compare --paired-method auto`, reworded | 16 worse, 12 better; McNemar p = 0.5716; CI [−0.0370, +0.0168] |
| Gate `--require-ci --paired-method auto --max-drop exact_match=0.02`, reworded | CHECK PASSED, exit 0 |
| Same gate, shortened | CHECK FAILED, exit 1: 32 worse, 8 better; p = 0.000182; CI [−0.0916, −0.0293] |
| lm-eval import, checkpoint 1 vs 2 (`--metric acc`) | 0.60 → 0.66; 8 worse, 23 better; p = 0.0107; CI [+0.0163, +0.1034] |
| Gate with checkpoint 2 as baseline, checkpoint 1 as candidate | CHECK FAILED, exit 1 |

Note for section 2: the plain `osel check` also prints a warning suggesting
`--paired-method auto`, because the default bootstrap interval can be too narrow for pass/fail
metrics. That warning leads straight into section 3.

## Common questions and misconceptions

**"The two intervals overlap, so the models are not different."**
Overlapping per-model intervals do not show that two models are equal, even for independent
samples. For two models scored on the same questions, the per-model intervals also ignore the
pairing. In Exercise 1 the intervals overlap, yet the paired comparison gives p = 0.0003.

**"p = 0.07, so C is no better than A."**
A large p-value means the data cannot tell. The A vs C interval [−0.002, +0.122] is consistent
with no gap and with a 12-point gap. Exercise 2 shows that this benchmark had only a 44% chance of
detecting a true 6-point gap at that disagreement rate.

**"The p-value is the probability that B is not better."**
No. It is the probability of a split of flipped questions at least as lopsided as the one observed
(in either direction), assuming each flipped question is a fair coin toss between A and B.

**"Why do the questions both models got right (or both got wrong) not count?"**
They count for the accuracies, but they say nothing about which model is better: they appear in
both scores and cancel in the difference. The McNemar test uses only the flipped questions. The
paired interval uses all N, because the gap is measured per question over all questions.

**"A bigger gap is always stronger evidence."**
Not on its own. A vs B and A vs C have the same 6-point gap. What matters is the gap relative to
how often the models disagree, and the number of questions.

**"Why not just bootstrap everything?"**
osel's default paired interval is a percentile bootstrap, which works well for graded scores and
large samples. For pass/fail metrics on small eval sets it can be too narrow: osel's own
simulation found coverage as low as 51% at n = 10 against a nominal 95% (see the statistics
guide). `--paired-method auto` switches pass/fail metrics to the exact Newcombe interval and
McNemar test and keeps the bootstrap for graded metrics.

**"Can I just run the eval twice to see the noise?"**
Running twice measures run-to-run noise (sampling, temperature). It does not measure data noise
(which questions happen to be in the benchmark), and that is what this workshop is about. For
nondeterministic systems use both: several runs per side and `osel compare-repeated`, which splits
the noise into the two parts.

**"My questions come in groups (several per document, or templated variants)."**
osel assumes questions are independent. Clustered questions make every interval here too narrow
and every p-value too small. Say so when you report, or collapse each cluster to one score.

**"We track ten metrics. Can I gate on all of them?"**
Yes, but with ten metrics at 95% confidence, the chance that at least one shows a noise-level
"regression" is much higher than 5%. Pick one primary metric, or use
`osel check --require-ci --paired-method auto --p-adjust holm`. The class notebook's section 6
covers Holm's correction.

**"Should every gate use `--require-ci`?"**
It is a trade-off. `--require-ci` stops noise from failing builds, but on a small eval set it also
lets real regressions through, because the interval is wide. Use `osel power` to make the eval set
large enough for the smallest drop you care about. `--max-drop` sets a floor below which drops
never fail.

**"Does this work for LLM-as-judge scores, BLEU and other graded metrics?"**
osel compares graded per-example scores with a paired bootstrap. The exact McNemar machinery and
`osel power` are for pass/fail (0/1) metrics only. Corpus-level metrics that are not an average of
per-example scores (for example corpus BLEU) cannot be compared this way. The lm-eval importer
rejects them.

**"Is the exact paired method peer-reviewed?"**
The methods are standard: McNemar (1947) and Newcombe (1998, method 10). osel's implementation is
checked against independent reference calculations in its test suite, but its documentation states that it has not yet been
independently reviewed. Say this if asked.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `NameError: osel_cli` or `stats` | The setup and helper cells were skipped. Use *Runtime → Run all* |
| The setup cell takes more than a minute | It is installing from GitHub because the PyPI release is older than the workshop. Let it finish |
| `pip` fails on the venue network | Pair up, or follow along on GitHub, where the outputs are committed |
| Local Jupyter: `osel` command not found | The notebooks call `python -m osel`, so a terminal PATH is not needed. Restart the kernel after installing |
| Numbers differ from this guide | Check the osel version printed by the setup cell. Report differences in Discussions |
| A run ID or timestamp differs | Expected. Run IDs include the time; the statistics do not change |

## Exit quiz

Five questions, about 3 minutes. Answers follow.

1. Model A scores 70% and model B 76% on the same 300 questions. Their separate 95% intervals
   overlap. What can you conclude?
   (a) The models are not different. (b) B is better. (c) Nothing yet: compare them paired.
2. On 300 questions, B is right and A wrong on 30 questions, and A right and B wrong on 10. The
   rest are ties. Which numbers does the exact McNemar test use, and does it find a difference
   at the 5% level?
3. A paired comparison gives McNemar p = 0.07 and a 95% interval of [−0.002, +0.122] for the
   accuracy gap. Which statement is correct?
   (a) The models are equal. (b) The data cannot tell whether there is a gap. (c) There is a
   7% chance that the models are equal.
4. A benchmark has 164 questions, and two models disagree on about 15% of them. Roughly how often
   would a true 5-point improvement be detected (exact McNemar, 5% level)?
   (a) about 95% of the time (b) about 80% (c) about 30%
5. Which command fails a pull request only when the drop in a pass/fail metric is larger than the
   noise, and what exit code does it return on a regression?

### Answers

1. **(c).** Overlapping per-model intervals do not show equality, and they ignore that both models
   answered the same questions. Use `osel compare --paired-method auto`.
2. **The 30 and the 10** (the flipped questions); ties do not enter the test. Yes:
   `osel.stats.mcnemar_exact(10, 30)` = 0.0022, below 0.05. (The paired 95% interval for the
   gap, with 200 both right and 60 both wrong, is [+0.025, +0.108].)
3. **(b).** The interval includes 0, so the data cannot tell. It does not show the models are
   equal, and a p-value is not the probability that a hypothesis is true.
4. **(c).** `osel.stats.mcnemar_power(164, 0.15, 0.05)` = 0.30. `osel power --questions 164
   --disagreement 0.15` reports a minimum detectable gap of 8.7 points.
5. `osel check --baseline B --current C --require-ci --paired-method auto` (optionally with
   `--max-drop METRIC=X`). It exits **1** on a regression, 0 when it passes, and 2 on invalid input.

## Feedback

At the end, point people to the optional 30-second ["I ran osel" check-in](https://github.com/orridian/osel/issues/new?template=i_ran_osel.yml)
(a public GitHub issue form; two multiple-choice questions are required, nothing personal is
asked). Workshop feedback is welcome in [GitHub Discussions](https://github.com/orridian/osel/discussions). Both are public, so remind
people not to post personal or confidential data. Do not collect names or emails for us. If you adapt or translate the workshop, a short
note in Discussions helps other facilitators find your version.
