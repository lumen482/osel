---
title: "What to report when you compare two models or prompts: a checklist"
description: "A checklist for reporting that one model, prompt or system beats another on an evaluation: data, metrics, intervals and repeated runs."
---

# Eval comparison reporting checklist

Use this when you report that one model, prompt or system is better than another on an evaluation. Each item says what to report, why it matters, and how osel provides it.

Status: **draft v0.1, open for comment.** It builds on published guidance, cited below, and invites corrections from anyone. Open an issue or discussion to suggest changes.

## A. What was compared

1. **The two systems, fully specified.** Model and version, prompt, decoding settings (temperature, top-p, max tokens), tools, and any retrieval index. *osel:* each run record stores its config.
2. **The dataset identity.** Not just its name: a content hash, so a reader can tell whether the questions changed. *osel:* `dataset.identity` is a hash of the canonical examples, and comparisons refuse mismatched hashes.
3. **Metric definitions and versions.** *osel:* each metric has a version, and comparisons refuse a version change.

## B. How much data

4. **Number of examples (n), and how many were scored on both sides.** *osel:* `paired_n`.
5. **For pass/fail metrics, the discordant counts:** how many items flipped each way. These, not n, decide what can be concluded. *osel:* `discordant_b` and `discordant_c` with `--paired-method auto`.
6. **Number of runs per side,** and how they differ (seeds, sampling). With one run, run-to-run noise is not measured. *osel:* `osel compare-repeated` reports k and splits run-to-run from data noise.
7. **Sampling and stopping rules, and budget.** Was the eval size fixed in advance? Did anyone stop early, or rerun until a result looked good? Report it either way.

## C. The comparison itself

8. **The difference, with a paired confidence interval,** not two separate scores. *osel:* `paired_ci_low` and `paired_ci_high`.
9. **The method behind the interval.** For pass/fail metrics on small sets, use an exact interval such as Newcombe's paired score interval, because percentile bootstrap intervals can be too narrow. *osel:* `--paired-method auto`; see docs/statistics.md.
10. **A test, where the design supports one.** For example, the exact McNemar p-value for paired pass/fail data. *osel:* `mcnemar_p`.
11. **An effect size in the units readers care about,** such as percentage points, alongside the interval.
12. **Multiple comparisons.** If you compared several metrics, models or prompts, say how many, and whether you corrected for that (for example Holm). Without a correction, about 1 in 20 null comparisons looks "significant".
13. **Individual rates with Wilson intervals** when you report a single pass rate rather than a difference.

## D. Honest limits

14. **What the interval does not cover:** clustered items (several questions per document or repository), prompt sensitivity, judge-model variance, and distribution shift.
15. **Errors and missing results,** counted per side and not silently dropped. *osel:* `n_errors` per metric, plus warnings for missing or extra prediction IDs.
16. **Code and data for reproduction,** or a statement of why they cannot be shared.

## A one-line test

If your report says "B beats A", a reader should be able to find the paired interval, the method used to get it, n and the discordant counts (or k runs), and the dataset hash, without emailing you.

## References

- Ortin, F. et al. SafeLLM4SE: statistical evaluation and reporting for LLM-based software engineering systems.
- Miller, E. (2024). Adding error bars to evals: a statistical approach to language model evaluations. arXiv 2411.00640.
- Wang, S. I. et al. Measuring all the noises of LLM evals. arXiv 2512.21326.
- Bowyer, S., Aitchison, L., Ivanova, D. R. (2025). Position: Don't use the CLT in LLM evals with fewer than a few hundred datapoints. arXiv 2503.01747.
- Newcombe, R. G. (1998). Improved confidence intervals for the difference between binomial proportions based on paired data. *Statistics in Medicine* 17, 2635–2650.
- osel leaderboard audit (2026): 84% of adjacent leaderboard ranks across 27 benchmarks are not statistically resolved. [research/leaderboard-audit](https://github.com/orridian/osel/tree/main/research/leaderboard-audit).
