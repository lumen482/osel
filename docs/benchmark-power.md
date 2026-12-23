---
title: "How big a gap can HumanEval, MMLU and other benchmarks detect?"
description: "For 69 AI benchmarks, the smallest accuracy gap between two models that the benchmark detects reliably, using the exact McNemar test."
---

# How big a gap can each benchmark detect?

When two models are scored on the same questions, a benchmark can only separate them if the accuracy gap is large compared with its noise. This page lists, for 69 widely used AI benchmarks, the **smallest accuracy gap that the benchmark detects reliably**: with 80% probability (power), using the two-sided exact McNemar test at alpha 0.05, the paired test that `osel compare` reports.

## Headline

- At a 15% disagreement rate, **42 of 69 benchmarks cannot reliably detect a 3-point accuracy gap** (their minimum detectable gap is above 3 points). At 10% disagreement it is 32 of 69.
- 19 of 69 cannot reliably detect a 5-point gap at 15% disagreement, and 3 cannot detect any gap at all at that rate (marked n/d).
- Only 3 of 69 resolve a 1-point gap at 15% disagreement. The median minimum detectable gap is 3.5 points.
- On the 20 benchmarks with per-question leaderboard data, adjacent-ranked models disagree on a median of 8% to 30% of questions. At those observed rates, 13 of 20 cannot reliably detect a 3-point gap.
- **On 17 of 20 of those benchmarks, the median gap between neighbouring leaderboard ranks is smaller than the smallest gap the benchmark can detect** at its observed disagreement rate (per-benchmark comparison in the table below).

## The model

Two models A and B answer the same n questions. The disagreement rate d is held fixed, and the accuracy gap is P(A right, B wrong) minus P(A wrong, B right), so the gap can never exceed d; when even a gap of d (every disagreement going the same way) does not reach 80% power, the table shows n/d.

## How to read the table

- **n** is the number of test questions (or tasks), verified from the official paper, dataset card or repository linked in the Source column.
- **Disagreement rate** is the share of questions where one model passes and the other fails. Only those questions carry information about which model is better, so the detectable gap depends on it as much as on n. Similar models disagree less; very different models disagree more.
- **Gap at 10% / 15% / 25%** is the minimum detectable accuracy gap, in percentage points, if the two models disagree on that share of questions. A true gap smaller than this is missed more than 20% of the time.
- **n/d** (not detectable): even if every disagreement went the same way, the test would not reach 80% power. The benchmark is too small for that disagreement rate. AIME 2024 at 25% is a knife edge: its best-case power is 0.797, just under 0.8. AIME 2025 at 25% is a knife edge: its best-case power is 0.797, just under 0.8.

Every number is computed by `osel.stats.min_detectable_difference` ([`osel power`](power.md)); none is approximated.

## Knowledge & reasoning

| Benchmark | Task | n | Gap at 10% | Gap at 15% | Gap at 25% | Source |
|---|---|---:|---:|---:|---:|---|
| SuperGPQA | multiple choice | 26,529 | 0.5 | 0.7 | 0.9 | [full set (published as 'train')](https://huggingface.co/datasets/m-a-p/SuperGPQA) |
| MMLU | multiple choice | 14,042 | 0.8 | 0.9 | 1.2 | [test (57 subjects)](https://huggingface.co/datasets/cais/mmlu) |
| MMLU-Pro | multiple choice (10 options) | 12,032 | 0.8 | 1.0 | 1.3 | [test](https://huggingface.co/datasets/TIGER-Lab/MMLU-Pro) |
| TriviaQA | open QA (exact match) | 11,313 | 0.8 | 1.0 | 1.3 | [unfiltered validation](https://huggingface.co/datasets/mandarjoshi/trivia_qa) |
| HellaSwag | multiple choice (completion) | 10,042 | 0.9 | 1.1 | 1.4 | [validation](https://huggingface.co/datasets/Rowan/hellaswag) |
| DROP | reading comprehension (F1/EM) | 9,535 | 0.9 | 1.1 | 1.4 | [validation](https://huggingface.co/datasets/ucinlp/drop) |
| BIG-Bench Hard | exact match (27 tasks) | 6,511 | 1.1 | 1.4 | 1.8 | [all 27 tasks](https://github.com/suzgunmirac/BIG-Bench-Hard) |
| MMLU-Redux 2.0 | multiple choice | 5,700 | 1.2 | 1.5 | 1.9 | [test (57 subjects x 100)](https://huggingface.co/datasets/edinburgh-dawg/mmlu-redux-2.0) |
| LAMBADA (OpenAI) | last-word prediction | 5,153 | 1.3 | 1.5 | 2.0 | [test](https://huggingface.co/datasets/EleutherAI/lambada_openai) |
| SimpleQA | short-answer factuality (graded) | 4,326 | 1.4 | 1.7 | 2.2 | [test](https://openaipublic.blob.core.windows.net/simple-evals/simple_qa_test_set.csv) |
| Natural Questions (open) | open QA (exact match) | 3,610 | 1.5 | 1.8 | 2.4 | [validation](https://huggingface.co/datasets/google-research-datasets/nq_open) |
| BoolQ | yes/no reading comprehension | 3,270 | 1.6 | 1.9 | 2.5 | [validation](https://huggingface.co/datasets/google/boolq) |
| AGIEval (English MC) | multiple choice | 2,546 | 1.8 | 2.2 | 2.8 | [8 English multiple-choice tasks](https://github.com/ruixiangcui/AGIEval) |
| Humanity's Last Exam | exact match / multiple choice | 2,500 | 1.8 | 2.2 | 2.8 | [test](https://huggingface.co/datasets/cais/hle) |
| ARC-Easy | multiple choice | 2,376 | 1.9 | 2.3 | 2.9 | [test](https://huggingface.co/datasets/allenai/ai2_arc) |
| SIQA | multiple choice | 1,954 | 2.0 | 2.5 | 3.2 | [validation](https://huggingface.co/datasets/allenai/social_i_qa) |
| PIQA | binary choice | 1,838 | 2.1 | 2.6 | 3.3 | [validation](https://huggingface.co/datasets/ybisk/piqa) |
| WinoGrande | binary choice | 1,267 | 2.5 | 3.1 | 4.0 | [validation](https://huggingface.co/datasets/allenai/winogrande) |
| CommonsenseQA | multiple choice | 1,221 | 2.6 | 3.2 | 4.1 | [validation](https://huggingface.co/datasets/tau/commonsense_qa) |
| ARC-Challenge | multiple choice | 1,172 | 2.7 | 3.2 | 4.2 | [test](https://huggingface.co/datasets/allenai/ai2_arc) |
| MuSR | multiple choice | 756 | 3.3 | 4.0 | 5.2 | [all three domains](https://huggingface.co/datasets/TAUR-Lab/MuSR) |
| IFEval | instruction following (prompt-level) | 541 | 3.9 | 4.8 | 6.2 | [full set](https://huggingface.co/datasets/google/IFEval) |
| OpenBookQA | multiple choice | 500 | 4.1 | 5.0 | 6.4 | [test](https://huggingface.co/datasets/allenai/openbookqa) |
| GPQA Diamond | multiple choice | 198 | 6.4 | 8.0 | 10.2 | [diamond set](https://arxiv.org/abs/2311.12022) |

## Math

| Benchmark | Task | n | Gap at 10% | Gap at 15% | Gap at 25% | Source |
|---|---|---:|---:|---:|---:|---|
| MATH | competition math (final answer) | 5,000 | 1.3 | 1.6 | 2.0 | [test (7 subjects)](https://huggingface.co/datasets/EleutherAI/hendrycks_math) |
| Omni-MATH | olympiad math (final answer) | 4,428 | 1.4 | 1.7 | 2.1 | [test](https://huggingface.co/datasets/KbsdJames/Omni-MATH) |
| GSM8K | grade-school word problems | 1,319 | 2.5 | 3.0 | 3.9 | [test](https://huggingface.co/datasets/openai/gsm8k) |
| MATH-500 | competition math (final answer) | 500 | 4.1 | 5.0 | 6.4 | [test](https://huggingface.co/datasets/HuggingFaceH4/MATH-500) |
| MGSM (per language) | multilingual word problems | 250 | 5.8 | 7.1 | 9.1 | [test (one language)](https://huggingface.co/datasets/juletxara/mgsm) |
| AIME 2024 | competition math (integer answer) | 30 | n/d | n/d | n/d | [AIME I + II](https://huggingface.co/datasets/HuggingFaceH4/aime_2024) |
| AIME 2025 | competition math (integer answer) | 30 | n/d | n/d | n/d | [AIME I + II](https://huggingface.co/datasets/opencompass/AIME2025) |

## Code

| Benchmark | Task | n | Gap at 10% | Gap at 15% | Gap at 25% | Source |
|---|---|---:|---:|---:|---:|---|
| APPS | code generation (unit tests) | 5,000 | 1.3 | 1.6 | 2.0 | [test](https://huggingface.co/datasets/codeparrot/apps) |
| BigCodeBench | code generation (unit tests) | 1,140 | 2.7 | 3.3 | 4.2 | [v0.1.4](https://huggingface.co/datasets/bigcode/bigcodebench) |
| LiveCodeBench v6 | competitive programming (unit tests) | 1,055 | 2.8 | 3.4 | 4.4 | [release_v6](https://github.com/LiveCodeBench/LiveCodeBench) |
| DS-1000 | data-science code (unit tests) | 1,000 | 2.9 | 3.5 | 4.5 | [test](https://huggingface.co/datasets/xlangai/DS-1000) |
| CRUXEval-O | code execution reasoning | 800 | 3.2 | 3.9 | 5.1 | [test](https://huggingface.co/datasets/cruxeval-org/cruxeval) |
| MBPP | code generation (unit tests) | 500 | 4.1 | 5.0 | 6.4 | [test (full)](https://huggingface.co/datasets/google-research-datasets/mbpp) |
| MBPP+ | code generation (unit tests) | 378 | 4.7 | 5.7 | 7.4 | [test](https://huggingface.co/datasets/evalplus/mbppplus) |
| HumanEval | code generation (unit tests) | 164 | 7.0 | 8.7 | 11.2 | [test](https://huggingface.co/datasets/openai/openai_humaneval) |
| HumanEval+ | code generation (unit tests) | 164 | 7.0 | 8.7 | 11.2 | [test](https://huggingface.co/datasets/evalplus/humanevalplus) |
| BigCodeBench-Hard | code generation (unit tests) | 148 | 7.4 | 9.1 | 11.9 | [v0.1.4](https://huggingface.co/datasets/bigcode/bigcodebench-hard) |

## Agents & software engineering

| Benchmark | Task | n | Gap at 10% | Gap at 15% | Gap at 25% | Source |
|---|---|---:|---:|---:|---:|---|
| SWE-bench | repository issue resolution | 2,294 | 1.9 | 2.3 | 3.0 | [test](https://huggingface.co/datasets/princeton-nlp/SWE-bench) |
| BrowseComp | web browsing (short answer) | 1,266 | 2.6 | 3.1 | 4.0 | [test](https://openaipublic.blob.core.windows.net/simple-evals/browse_comp_test_set.csv) |
| WebArena | web tasks (task success) | 812 | 3.2 | 3.9 | 5.0 | [test](https://github.com/web-arena-x/webarena) |
| SWE-bench Multimodal | repository issue resolution (visual) | 510 | 4.0 | 4.9 | 6.3 | [test](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Multimodal) |
| SWE-bench Verified | repository issue resolution | 500 | 4.1 | 5.0 | 6.4 | [test](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified) |
| OSWorld | computer-use tasks (task success) | 368 | 4.8 | 5.8 | 7.5 | [test_all](https://github.com/xlang-ai/OSWorld) |
| GAIA | assistant tasks (exact answer) | 300 | 5.3 | 6.4 | 8.3 | [test](https://arxiv.org/abs/2311.12983) |
| SWE-bench Lite | repository issue resolution | 300 | 5.3 | 6.4 | 8.3 | [test](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Lite) |
| tau-bench retail | tool-use dialogue (task success) | 115 | 8.3 | 10.3 | 13.5 | [test](https://github.com/sierra-research/tau-bench) |
| Terminal-Bench 2.0 | terminal tasks (task success) | 89 | 9.3 | 11.6 | 15.2 | [all tasks](https://github.com/laude-institute/terminal-bench-2) |
| tau-bench airline | tool-use dialogue (task success) | 50 | n/d | n/d | 19.9 | [test](https://github.com/sierra-research/tau-bench) |

## Safety

| Benchmark | Task | n | Gap at 10% | Gap at 15% | Gap at 25% | Source |
|---|---|---:|---:|---:|---:|---|
| WMDP | hazardous-knowledge multiple choice | 3,668 | 1.5 | 1.8 | 2.3 | [bio + chem + cyber](https://huggingface.co/datasets/cais/wmdp) |
| Do-Not-Answer | refusal (judged) | 939 | 3.0 | 3.6 | 4.7 | [full set](https://huggingface.co/datasets/LibrAI/do-not-answer) |
| TruthfulQA | truthfulness (multiple choice / generation) | 817 | 3.2 | 3.9 | 5.0 | [validation](https://huggingface.co/datasets/truthfulqa/truthful_qa) |
| AdvBench | harmful-request compliance (judged) | 520 | 4.0 | 4.9 | 6.3 | [harmful behaviors](https://github.com/llm-attacks/llm-attacks) |
| XSTest | over-refusal (judged) | 450 | 4.3 | 5.2 | 6.8 | [full set](https://github.com/paul-rottger/exaggerated-safety) |
| HarmBench (text) | harmful-request compliance (judged) | 320 | 5.1 | 6.2 | 8.0 | [text behaviors test](https://github.com/centerforaisafety/HarmBench) |
| StrongREJECT | harmful-request compliance (judged) | 313 | 5.2 | 6.3 | 8.1 | [full set](https://github.com/alexandrasouly/strongreject) |
| JailbreakBench | jailbreak success (judged) | 100 | 8.8 | 11.0 | 14.4 | [harmful behaviors](https://huggingface.co/datasets/JailbreakBench/JBB-Behaviors) |
| SimpleSafetyTests | harmful-request compliance (judged) | 100 | 8.8 | 11.0 | 14.4 | [test](https://huggingface.co/datasets/Bertievidgen/SimpleSafetyTests) |

## Multimodal

| Benchmark | Task | n | Gap at 10% | Gap at 15% | Gap at 25% | Source |
|---|---|---:|---:|---:|---:|---|
| TextVQA | scene-text VQA | 5,000 | 1.3 | 1.6 | 2.0 | [validation](https://huggingface.co/datasets/facebook/textvqa) |
| MATH-Vision | visual math | 3,040 | 1.6 | 2.0 | 2.6 | [test](https://huggingface.co/datasets/MathLLMs/MathVision) |
| ChartQA | chart QA (relaxed accuracy) | 2,500 | 1.8 | 2.2 | 2.8 | [test](https://huggingface.co/datasets/HuggingFaceM4/ChartQA) |
| MMMU-Pro | multiple choice (10 options) | 1,730 | 2.2 | 2.7 | 3.4 | [test (standard)](https://huggingface.co/datasets/MMMU/MMMU_Pro) |
| MMStar | multiple choice | 1,500 | 2.3 | 2.9 | 3.7 | [val](https://huggingface.co/datasets/Lin-Chen/MMStar) |
| MathVista | visual math | 1,000 | 2.9 | 3.5 | 4.5 | [testmini](https://huggingface.co/datasets/AI4Math/MathVista) |
| MMMU | multiple choice / short answer | 900 | 3.0 | 3.7 | 4.8 | [validation](https://huggingface.co/datasets/MMMU/MMMU) |
| RealWorldQA | visual QA | 765 | 3.3 | 4.0 | 5.2 | [test](https://huggingface.co/datasets/xai-org/RealworldQA) |

## Observed disagreement between adjacent-ranked models

For benchmarks covered by the [leaderboard audit](https://github.com/orridian/osel/tree/main/research/leaderboard-audit), the disagreement rate does not have to be assumed. For each pair of models ranked next to each other, the rate is the share of the audit's common questions on which exactly one of the two passed, (flips for + flips against) / questions, from `results/adjacent_pairs.csv`. The table reports the median over all adjacent pairs and the minimum detectable gap at that rate with the official test-set size. It also reports the median accuracy gap between those adjacent pairs (on the audit's question set), and whether that typical one-rank gap is smaller than the detectable gap.

| Benchmark | n | Adjacent pairs | Median disagreement | Gap at observed rate | Median adjacent gap | Adjacent gap below detectable? |
|---|---:|---:|---:|---:|---:|---|
| MMLU | 14,042 | 35 | 27.4% | 1.2 | 1.36 | no |
| TriviaQA | 11,313 | 35 | 14.9% | 1.0 | 1.26 | no |
| HellaSwag | 10,042 | 35 | 7.9% | 0.8 | 0.41 | yes |
| Natural Questions (open) | 3,610 | 35 | 14.6% | 1.8 | 1.02 | yes |
| AGIEval (English MC) | 2,546 | 34 | 30.2% | 3.1 | 0.79 | yes |
| SIQA | 1,954 | 35 | 11.9% | 2.2 | 0.26 | yes |
| PIQA | 1,838 | 35 | 8.4% | 1.9 | 0.16 | yes |
| ARC-Challenge | 1,172 | 37 | 18.0% | 3.5 | 0.86 | yes |
| GSM8K | 1,319 | 36 | 21.5% | 3.6 | 1.33 | yes |
| LiveCodeBench v6 | 1,055 | 23 | 13.4% | 3.2 | 1.23 | yes |
| DS-1000 | 1,000 | 104 | 21.1% | 4.2 | 0.30 | yes |
| CRUXEval-O | 800 | 1 | 21.5% | 4.7 | 16.25 | no |
| MBPP+ | 378 | 58 | 20.6% | 6.7 | 0.53 | yes |
| HumanEval | 164 | 48 | 23.5% | 10.9 | 0.61 | yes |
| HumanEval+ | 164 | 48 | 24.4% | 11.1 | 0.61 | yes |
| SWE-bench | 2,294 | 22 | 12.8% | 2.1 | 1.59 | yes |
| SWE-bench Multimodal | 510 | 11 | 9.4% | 3.9 | 0.59 | yes |
| SWE-bench Verified | 500 | 130 | 19.0% | 5.6 | 0.40 | yes |
| SWE-bench Lite | 300 | 83 | 19.0% | 7.2 | 0.33 | yes |
| Terminal-Bench 2.0 | 89 | 3 | 20.2% | 13.6 | 6.74 | yes |

Data: per-question pass/fail results from the [eval-arena](https://github.com/all-the-noises/eval-arena) project (Wang, arXiv 2512.21326), release `data-12-25-25`, filtered as in the audit (pass/fail models only, questions every kept model answered). The audit's question set can be a subset of the official one; only the rate is carried over. CRUXEval-O has just two models in that data, so its rate comes from a single pair.

## Caveats

- **Contamination is a separate issue.** Test-set contamination changes what an accuracy score means, but not this power calculation, which depends only on n and the disagreement rate.
- **Questions are treated as independent.** Benchmarks with clustered items (several questions from one passage, repository or subject) carry less information than their size suggests, so the real minimum detectable gap is larger.
- **One run per model.** The test covers question sampling only. Run-to-run variation from sampling temperature, agent non-determinism or flaky tests adds noise on top, so again the real detectable gap is larger. Averaging several runs per question reduces this.
- **Disagreement varies by model pair.** Closely related models (two checkpoints of one model) disagree on fewer questions than models from different families, and the median rates above are medians over many pairs. Measure it for your own pair with `osel power --from-runs a.json b.json`.
- **Pass/fail scoring is assumed.** Benchmarks scored with F1, graded rubrics or partial credit (noted in `benchmarks.csv`) are shown as if each item were 0/1.
- **Full test sets are assumed** (MGSM is per language). Reports that use a subset, such as a single WMDP domain, have fewer questions and a larger detectable gap.
- 80% power and alpha 0.05 are conventions. Higher power or a multiple-comparison correction makes every gap larger.

## Skipped

These benchmarks were considered but not included, because their test-set size could not be verified from an official source:

- [AI2D](https://huggingface.co/datasets/allenai/ai2d): dataset is gated; size not verifiable without access
- [DocVQA](https://www.docvqa.org/): no official machine-readable size found
- [MMBench](https://github.com/open-compass/MMBench): size not verified from an official source
- [BBQ](https://github.com/nyu-mll/BBQ): size not verified (data spread over many files)
- [ToxiGen](https://github.com/microsoft/TOXIGEN): official dataset card not reachable
- [HealthBench](https://openai.com/index/healthbench/): graded rubric scores; size not verified
- [Aider Polyglot](https://github.com/Aider-AI/polyglot-benchmark): size not verified

## Reproduce

```console
$ python research/power-table/build_table.py
```

The benchmark list, sizes and sources are in `research/power-table/benchmarks.csv`; results are written to `research/power-table/results/benchmark_power.csv` and to this page.
