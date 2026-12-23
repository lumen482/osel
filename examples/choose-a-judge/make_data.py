"""Write the SYNTHETIC label files (deterministic; standard library only).

No person labelled anything and no model was called. How often each "judge" is right is fixed
below, so the result is a property of this file and says nothing about any real judge or prompt.
"""

import json
import random
from pathlib import Path

HERE = Path(__file__).parent

# (human label, short prompt's label, rubric prompt's label): number of answers
COUNTS = {
    ("fail", "fail", "fail"): 46,
    ("fail", "fail", "pass"): 4,
    ("fail", "pass", "fail"): 20,
    ("fail", "pass", "pass"): 10,
    ("pass", "pass", "pass"): 135,
    ("pass", "pass", "fail"): 17,
    ("pass", "fail", "pass"): 3,
    ("pass", "fail", "fail"): 5,
}


def main(out=HERE):
    rng = random.Random("choose-a-judge")  # noqa: S311 - synthetic data
    triples = [labels for labels, count in COUNTS.items() for _ in range(count)]
    rng.shuffle(triples)
    for column, name in enumerate(["human", "judge_short", "judge_rubric"]):
        rows = [
            {"id": f"answer-{number:03d}", "label": labels[column], "synthetic": True}
            for number, labels in enumerate(triples, 1)
        ]
        text = "".join(json.dumps(row) + "\n" for row in rows)
        (Path(out) / f"{name}.jsonl").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
