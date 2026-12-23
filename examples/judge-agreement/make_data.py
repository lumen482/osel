"""Regenerate the synthetic label files in this folder (deterministic; standard library only).

The data are invented for the docs page "Is your LLM judge reliable?": 200 answers that
humans marked pass/fail and an LLM judge marked pass/fail, with a judge that is too lenient,
and 60 answers rated 1-5 by a human and by the judge.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).parent


def main() -> None:
    rng = random.Random(2026)  # noqa: S311 - synthetic data
    human, judge = [], []
    for i in range(1, 201):
        item = f"q{i:03d}"
        h = "pass" if rng.random() < 0.85 else "fail"
        if h == "pass":
            j = "pass" if rng.random() < 0.96 else "fail"
        else:
            j = "fail" if rng.random() < 0.55 else "pass"  # lenient on bad answers
        human.append({"id": item, "label": h})
        judge.append({"id": item, "label": j})
    judge = [r for r in judge if r["id"] not in {"q017", "q118", "q190"}]  # judge call failed
    for name, rows in (("human_pass_fail.jsonl", human), ("judge_pass_fail.jsonl", judge)):
        (HERE / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    rng = random.Random(7)  # noqa: S311 - synthetic data
    h_scores, j_scores = {}, {}
    for i in range(1, 61):
        item = f"a{i:02d}"
        true = rng.choice([1, 2, 3, 3, 4, 4, 4, 5, 5])
        h_scores[item] = true
        j_scores[item] = max(1, min(5, true + rng.choice([0, 0, 0, 1, 1, -1, 2])))
    (HERE / "human_scores.json").write_text(json.dumps(h_scores, indent=1) + "\n", encoding="utf-8")
    (HERE / "judge_scores.json").write_text(json.dumps(j_scores, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
