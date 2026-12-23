"""Write the SYNTHETIC data: cases.jsonl and answers/*.jsonl (deterministic; standard library only).

No model was called. How many answers each version gets right is fixed below, so the results are
a property of this file and say nothing about any real app or model.
"""

import json
import random
from pathlib import Path

HERE = Path(__file__).parent
PRODUCTS = [
    "desk lamp", "kettle", "backpack", "office chair", "headphones", "toaster", "rain jacket", "blender",
    "phone case", "yoga mat", "suitcase", "alarm clock", "water bottle", "keyboard", "cat tree", "tent",
    "heater", "bike helmet", "monitor", "frying pan", "sofa cover", "router", "drill", "picture frame",
]
QUESTIONS = [
    ("How long can I return the {p}?", "{n} days", (14, 30, 45, 60)),
    ("How long is the warranty on the {p}?", "{n} months", (6, 12, 24, 36)),
    ("What does shipping the {p} cost?", "{n} dollars", (3, 5, 8, 12)),
    ("How fast does the {p} arrive?", "{n} business days", (2, 4, 6, 9)),
    ("How many {p} units can I order at once?", "{n} units", (1, 4, 10, 25)),
]

V1_RIGHT = 96  # of 120
# version: (answers it breaks, answers it fixes) compared with v1
CHANGES = {"v2": (8, 5), "v3": (18, 3)}


def write_jsonl(path, rows):
    text = "".join(json.dumps(row) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8", newline="\n")


def main(out=HERE):
    out = Path(out)
    (out / "answers").mkdir(exist_ok=True)
    rng = random.Random("pytest-regression-gate")  # noqa: S311 - synthetic data
    cases, wrong_text = [], {}
    for product in PRODUCTS:
        for question, answer, numbers in QUESTIONS:
            case_id = f"case-{len(cases) + 1:03d}"
            right, wrong = rng.sample(numbers, 2)
            cases.append({
                "id": case_id,
                "question": question.format(p=product),
                "expected": answer.format(n=right),
                "synthetic": True,
            })
            wrong_text[case_id] = answer.format(n=wrong)

    ids = [case["id"] for case in cases]
    v1_right = set(rng.sample(ids, V1_RIGHT))
    right_by_version = {"v1": v1_right}
    for version, (breaks, fixes) in CHANGES.items():
        broken = set(rng.sample(sorted(v1_right), breaks))
        fixed = set(rng.sample(sorted(set(ids) - v1_right), fixes))
        right_by_version[version] = (v1_right - broken) | fixed

    write_jsonl(out / "cases.jsonl", cases)
    for version, right_ids in right_by_version.items():
        write_jsonl(out / "answers" / f"{version}.jsonl", [
            {
                "id": case["id"],
                "answer": f"It is {case['expected'] if case['id'] in right_ids else wrong_text[case['id']]}.",
                "synthetic": True,
            }
            for case in cases
        ])


if __name__ == "__main__":
    main()
