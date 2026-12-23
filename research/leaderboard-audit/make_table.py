"""Write table.tex (the whole Table 1 tabular) from the audit's results CSVs.

Numbers come unchanged from results/summary.csv and results/tied_with_top.csv; "models in file"
comes from sensitivity-output.txt (count of distinct models per raw eval-arena file).

Usage: python make_table.py RESULTS_DIR > table.tex
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

# file id -> (display name, family mark, models in file); dagger = eval-arena's own base-model runs
META = {
    "humaneval": ("HumanEval", "H", 49), "humaneval+": ("HumanEval+", "H", 49),
    "humaneval_hf": ("HumanEval$^\\dagger$", "H", 29),
    "mbpp": ("MBPP", "M", 59), "mbpp+": ("MBPP+", "M", 59),
    "lcb_codegen_v5": ("LiveCodeBench v5", "L", 24), "lcb_codegen_v6": ("LiveCodeBench v6", "L", 33),
    "lcb_codegen_v6_080124": ("LiveCodeBench v6 (080124)", "L", 33),
    "swebench-verified": ("SWE-bench Verified", "S", 131), "swebench-lite": ("SWE-bench Lite", "S", 84),
    "swebench-bash-only": ("SWE-bench bash-only", "S", 28), "swebench-test": ("SWE-bench full test", "S", 23),
    "swebench-multimodal": ("SWE-bench Multimodal", "", 12),
    "terminal-bench-2.0": ("Terminal-Bench 2.0", "", 7), "ds1000": ("DS-1000", "", 105),
    "safim_dedup": ("SAFIM (dedup.)", "", 22),
    "cruxeval_input_T0.2": ("CRUXEval-I ($T{=}0.2$)", "", 37),
    "cruxeval_output_T0.2": ("CRUXEval-O ($T{=}0.2$)", "", 37),
    "agi_english_hf": ("AGIEval (English)$^\\dagger$", "", 35),
    "arc_challenge_hf": ("ARC-Challenge$^\\dagger$", "", 38), "gsm8k_hf": ("GSM8K$^\\dagger$", "", 37),
    "hellaswag_hf": ("HellaSwag$^\\dagger$", "", 36), "mmlu_hf": ("MMLU$^\\dagger$", "", 36),
    "nq_hf": ("Natural Questions$^\\dagger$", "", 36), "piqa_hf": ("PIQA$^\\dagger$", "", 36),
    "siqa_hf": ("SIQA$^\\dagger$", "", 36), "tqa_hf": ("TriviaQA$^\\dagger$", "", 36),
}
ORDER = list(META)


def fmt_int(x: int) -> str:
    return f"{x:,}".replace(",", "{,}")


def fmt_p(p: float) -> str:
    if p < 0.001:
        return "$<0.001$"
    # Four decimals where three would round across the 0.05 threshold (TriviaQA: 0.0499).
    return f"{p:.4f}" if 0.0495 <= p < 0.0505 else f"{p:.3f}"


def main(results: str) -> None:
    r = Path(results)
    summ = {row["benchmark"]: row for row in csv.DictReader((r / "summary.csv").open(encoding="utf-8"))}
    tied = Counter(row["benchmark"] for row in csv.DictReader((r / "tied_with_top.csv").open(encoding="utf-8"))  # noqa: E501
                   if row["tied_with_top"] == "True" and int(row["rank"]) > 1)
    assert set(summ) == set(META), set(summ) ^ set(META)
    out = [
        "\\begin{tabular}{@{}llrrrrrr@{}}",
        "\\toprule",
        "Benchmark & Fam. & $n$ & Models & Not sep. & Adjacent & \\#1--\\#2 & \\#1--\\#2\\\\",
        " & & & kept/file & from \\#1 & unresolved & gap (pts) & $p$\\\\",
        "\\midrule",
    ]
    for b in ORDER:
        s = summ[b]
        name, fam, in_file = META[b]
        out.append(
            f"{name} & {fam} & {fmt_int(int(s['n_questions']))} & {s['n_models']}/{in_file} & {tied[b]} & "
            f"{s['unresolved_exact']}/{s['adjacent_pairs']} & {float(s['top1_gap_pts']):.2f} & "
            f"{fmt_p(float(s['top1_p']))}\\\\"
        )
    out += ["\\bottomrule", "\\end{tabular}", ""]
    sys.stdout.write("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1])
