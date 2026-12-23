---
title: "Is the #1 model really the best? Statistical ties on 27 benchmarks"
description: "Which models are statistically tied with #1 on 27 public benchmarks, from question-by-question paired tests on published results."
---

# Leaderboard ties: who is statistically tied with #1?

For each public benchmark below, the #1 model was compared question by question with every other model, using osel's exact paired test (McNemar plus Newcombe's paired interval). A model is **tied with #1** when the published per-question results cannot separate the two at the 5% level.

On **14 of 27** benchmarks, #1 is statistically tied with at least one other model.

Tied does not mean equally good. It means this data cannot tell which is better. Each model is tested separately against #1 without a multiple-comparison correction, so the tied groups are, if anything, slightly too small.

Data: per-question pass/fail results from the [eval-arena](https://github.com/all-the-noises/eval-arena) project (Wang, arXiv 2512.21326), release `data-12-25-25`, filtered as in the [leaderboard audit](https://github.com/orridian/osel/tree/main/research/leaderboard-audit): pass/fail models only, questions every model answered. Reproduce with `research/leaderboard-audit/tied_groups.py`.

| Benchmark | Questions | Models | #1 (accuracy) | Tied with #1 |
|---|---:|---:|---|---:|
| humaneval+ | 164 | 49 | claude-3-opus-20240229 (77.4%) | 11 |
| humaneval | 164 | 49 | claude-3-opus-20240229 (82.9%) | 7 |
| swebench-verified | 500 | 131 | 20250928_trae_doubao_seed_code (78.8%) | 5 |
| ds1000 | 1000 | 105 | claude-3-5-sonnet-20240620 (54.3%) | 4 |
| swebench-multimodal | 510 | 12 | 20250701_GUIRepair_o3 (36.5%) | 4 |
| mbpp+ | 378 | 59 | gpt-4-1106-preview (74.1%) | 3 |
| piqa_hf | 1838 | 36 | Mixtral-8x22B-v0.1 (85.4%) | 3 |
| swebench-lite | 300 | 84 | 20250625_ExpeRepair-v1_claude-4-sonnet-20250514 (60.3%) | 3 |
| swebench-bash-only | 500 | 28 | Claude 4.5 Opus medium (20251101) (74.4%) | 2 |
| terminal-bench-2.0 | 89 | 4 | Mux__GPT-5.2 (60.7%) | 2 |
| agi_english_hf | 2546 | 35 | Qwen1.5-110B (65.2%) | 1 |
| arc_challenge_hf | 1165 | 38 | dbrx-base (65.9%) | 1 |
| gsm8k_hf | 1319 | 37 | Qwen1.5-110B (84.1%) | 1 |
| humaneval_hf | 164 | 29 | Qwen1.5-110B (54.3%) | 1 |
| cruxeval_input_T0.2 | 800 | 2 | claude-3-opus-20240229+cot (73.4%) | 0 |
| cruxeval_output_T0.2 | 800 | 2 | claude-3-opus-20240229+cot (82.0%) | 0 |
| hellaswag_hf | 10042 | 36 | dbrx-base (88.7%) | 0 |
| lcb_codegen_v5 | 880 | 11 | Kimi-k1.6-IOI-high (86.0%) | 0 |
| lcb_codegen_v6 | 1055 | 24 | O4-Mini (High) (87.3%) | 0 |
| lcb_codegen_v6_080124 | 454 | 24 | O4-Mini (High) (80.2%) | 0 |
| mbpp | 378 | 59 | claude-3-opus-20240229 (89.4%) | 0 |
| mmlu_hf | 14042 | 36 | Qwen1.5-110B (81.1%) | 0 |
| nq_hf | 3610 | 36 | dbrx-base (48.8%) | 0 |
| safim_dedup | 17410 | 22 | deepseek-coder-33b (66.5%) | 0 |
| siqa_hf | 1954 | 36 | dbrx-base (66.2%) | 0 |
| swebench-test | 2294 | 23 | 20251027_salesforce_SAGE (44.2%) | 0 |
| tqa_hf | 11313 | 36 | dbrx-base (78.2%) | 0 |

## Tied groups

### humaneval+

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | claude-3-opus-20240229 | 77.4% | 0.00 | — |
| 2 | deepseek-coder-33b-instruct | 76.2% | 1.22 | 0.851 |
| 3 | opencodeinterpreter-ds-33b | 74.4% | 3.05 | 0.5 |
| 4 | mixtral-8x22b-instruct-v0.1 | 73.8% | 3.66 | 0.307 |
| 5 | speechless-codellama-34b | 72.6% | 4.88 | 0.215 |
| 6 | HuggingFaceH4--starchat2-15b-v0.1 | 72.0% | 5.49 | 0.108 |
| 7 | code-millenials-34b | 72.0% | 5.49 | 0.163 |
| 8 | deepseek-coder-6.7b-instruct | 72.0% | 5.49 | 0.175 |
| 9 | meta-llama-3-70b-instruct | 72.0% | 5.49 | 0.108 |
| 10 | deepseek-coder-7b-instruct-v1.5 | 71.3% | 6.10 | 0.0987 |
| 11 | gpt-3.5-turbo | 70.7% | 6.71 | 0.0708 |
| 12 | opencodeinterpreter-ds-6.7b | 70.7% | 6.71 | 0.0708 |

### humaneval

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | claude-3-opus-20240229 | 82.9% | 0.00 | — |
| 2 | deepseek-coder-33b-instruct | 81.7% | 1.22 | 0.845 |
| 3 | meta-llama-3-70b-instruct | 77.4% | 5.49 | 0.108 |
| 4 | opencodeinterpreter-ds-33b | 77.4% | 5.49 | 0.136 |
| 5 | speechless-codellama-34b | 77.4% | 5.49 | 0.15 |
| 6 | claude-3-haiku-20240307 | 76.8% | 6.10 | 0.0755 |
| 7 | gpt-3.5-turbo | 76.8% | 6.10 | 0.0872 |
| 8 | mixtral-8x22b-instruct-v0.1 | 76.2% | 6.71 | 0.0614 |

### swebench-verified

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | 20250928_trae_doubao_seed_code | 78.8% | 0.00 | — |
| 2 | 20251120_livesweagent_gemini-3-pro-preview | 77.4% | 1.40 | 0.457 |
| 3 | 20250804_epam-ai-run-claude-4-sonnet | 76.8% | 2.00 | 0.26 |
| 4 | 20250902_atlassian-rovo-dev | 76.8% | 2.00 | 0.203 |
| 5 | 20250819_ACoder | 76.4% | 2.40 | 0.182 |
| 6 | 20250901_warp | 75.6% | 3.20 | 0.0599 |

### ds1000

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | claude-3-5-sonnet-20240620 | 54.3% | 0.00 | — |
| 2 | gpt-4-turbo-2024-04-09 | 54.0% | 0.30 | 0.896 |
| 3 | deepseek-ai-deepseek-coder-V2-SFT | 53.2% | 1.10 | 0.547 |
| 4 | Qwen-Qwen2-72B-Instruct | 52.8% | 1.50 | 0.41 |
| 5 | mistralai-Codestral-22B-v0.1 | 51.2% | 3.10 | 0.0611 |

### swebench-multimodal

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | 20250701_GUIRepair_o3 | 36.5% | 0.00 | — |
| 2 | 20251117_codefuse_pycfuse_svr | 36.5% | 0.00 | 1 |
| 3 | 20250611_Refact_Agent_claude-4-sonnet | 36.1% | 0.39 | 0.885 |
| 4 | 20250528_OpenHands-Versa-claude4 | 34.9% | 1.57 | 0.35 |
| 5 | 20250531_GUIRepair_o4mini | 34.3% | 2.16 | 0.144 |

### mbpp+

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | gpt-4-1106-preview | 74.1% | 0.00 | — |
| 2 | claude-3-opus-20240229 | 73.5% | 0.53 | 0.901 |
| 3 | deepseek-coder-33b-instruct | 70.4% | 3.70 | 0.13 |
| 4 | claude-3-sonnet-20240229 | 69.8% | 4.23 | 0.0681 |

### piqa_hf

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | Mixtral-8x22B-v0.1 | 85.4% | 0.00 | — |
| 2 | dbrx-base | 85.4% | 0.05 | 1 |
| 3 | Meta-Llama-3-70B | 84.4% | 0.98 | 0.105 |
| 4 | Qwen1.5-110B | 84.3% | 1.09 | 0.0953 |

### swebench-lite

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | 20250625_ExpeRepair-v1_claude-4-sonnet-20250514 | 60.3% | 0.00 | — |
| 2 | 20250425_Refact_Agent | 60.0% | 0.33 | 1 |
| 3 | 20250906_KGCompass_claude-4-sonnet-20250514 | 58.3% | 2.00 | 0.526 |
| 4 | 20250526_sweagent_claude-4-sonnet-20250514 | 56.7% | 3.67 | 0.144 |

### swebench-bash-only

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | Claude 4.5 Opus medium (20251101) | 74.4% | 0.00 | — |
| 2 | Gemini 3 Pro Preview (2025-11-18) | 74.2% | 0.20 | 1 |
| 3 | GPT-5.2 (2025-12-11) (high reasoning) | 71.8% | 2.60 | 0.105 |

### terminal-bench-2.0

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | Mux__GPT-5.2 | 60.7% | 0.00 | — |
| 2 | Mux__Claude-Opus-4.5 | 58.4% | 2.25 | 0.804 |
| 3 | OpenCode__Claude-Opus-4.5 | 51.7% | 8.99 | 0.115 |

### agi_english_hf

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | Qwen1.5-110B | 65.2% | 0.00 | — |
| 2 | Meta-Llama-3-70B | 63.7% | 1.53 | 0.106 |

### arc_challenge_hf

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | dbrx-base | 65.9% | 0.00 | — |
| 2 | Meta-Llama-3-70B | 65.0% | 0.94 | 0.495 |

### gsm8k_hf

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | Qwen1.5-110B | 84.1% | 0.00 | — |
| 2 | Meta-Llama-3-70B | 82.7% | 1.36 | 0.247 |

### humaneval_hf

| Rank | Model | Accuracy | Gap to #1 (pts) | p vs #1 |
|---:|---|---:|---:|---:|
| 1 | Qwen1.5-110B | 54.3% | 0.00 | — |
| 2 | dbrx-base | 46.9% | 7.32 | 0.104 |

