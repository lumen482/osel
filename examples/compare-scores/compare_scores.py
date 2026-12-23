import csv
import json
import sys

import osel
from osel.report import render_comparison


class Score:
    """Use the score your script already wrote. Nothing is graded again."""

    name = "score"
    version = "1"
    higher_is_better = True  # False for an error, a cost or a latency

    def score(self, prediction, example):
        return float(prediction)


def load(path):
    scores = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        if path.endswith(".csv"):
            rows = list(csv.DictReader(f))
        else:
            rows = [json.loads(line) for line in f if line.strip()]
        for row in rows:
            if str(row["id"]) in scores:
                sys.exit(f"{path}: id {row['id']} appears twice")
            scores[str(row["id"])] = row["score"]
    return scores


def as_run(scores, name):
    examples = [{"id": i, "input": i} for i in scores]
    return osel.evaluate(examples, predictions=scores, metrics=["__main__:Score"], name=name)


old_path, new_path = sys.argv[1:3]
old, new = load(old_path), load(new_path)
if old.keys() != new.keys():
    sys.exit(f"these ids are in only one file: {sorted(old.keys() ^ new.keys())[:10]}")

old_run, new_run = as_run(old, old_path), as_run(new, new_path)
osel.save_run(old_run, "old_run.json")
osel.save_run(new_run, "new_run.json")
print(render_comparison(osel.compare_runs(old_run, new_run, paired_method="auto")))
