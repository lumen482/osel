"""Write the SYNTHETIC data in pilot/ and full/ (deterministic; standard library only).

No model was called. The number of questions each prompt gets right is fixed below, so the
"result" is a property of this file and says nothing about any real model or prompt.
"""

import json
import random
from pathlib import Path

HERE = Path(__file__).parent
CATEGORIES = ["billing", "delivery", "login", "refund"]

# (both right, only v1 right, only v2 right, both wrong)
COUNTS = {"pilot": (26, 2, 6, 6), "full": (456, 48, 88, 108)}


def write_jsonl(path, rows):
    text = "".join(json.dumps(row) + "\n" for row in rows)
    path.write_text(text, encoding="utf-8", newline="\n")


def main(out=HERE):
    for folder, counts in COUNTS.items():
        rng = random.Random(f"plan-before-spending/{folder}")  # noqa: S311 - synthetic data
        outcomes = [(True, True)] * counts[0] + [(True, False)] * counts[1]
        outcomes += [(False, True)] * counts[2] + [(False, False)] * counts[3]
        rng.shuffle(outcomes)
        data, v1, v2 = [], [], []
        for number, (v1_right, v2_right) in enumerate(outcomes, 1):
            question_id = f"{folder}-{number:03d}"
            right = rng.choice(CATEGORIES)
            wrong = rng.choice([c for c in CATEGORIES if c != right])
            data.append({
                "id": question_id,
                "input": f"[synthetic] Support ticket {question_id}, category to be predicted.",
                "reference": right,
                "metadata": {"synthetic": True},
            })
            v1.append({"id": question_id, "output": right if v1_right else wrong, "synthetic": True})
            v2.append({"id": question_id, "output": right if v2_right else wrong, "synthetic": True})
        target = Path(out) / folder
        target.mkdir(parents=True, exist_ok=True)
        write_jsonl(target / "questions.jsonl", data)
        write_jsonl(target / "answers_v1.jsonl", v1)
        write_jsonl(target / "answers_v2.jsonl", v2)


if __name__ == "__main__":
    main()
