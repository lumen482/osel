"""Regenerate the invented scores in this folder (seeded, so the files never change)."""

import csv
import random
from pathlib import Path

HERE = Path(__file__).parent
rng = random.Random(7)  # noqa: S311 - invented example data
rows = []
for i in range(1, 121):
    old = int(rng.random() < 0.62)
    new = old
    if old and rng.random() < 0.07:
        new = 0
    if not old and rng.random() < 0.35:
        new = 1
    judged = min(1, max(0, rng.gauss(0.62, 0.2)))
    rejudged = min(1, max(0, judged + rng.gauss(0.03, 0.12)))
    rows.append((f"q{i:03d}", old, new, round(judged, 2), round(rejudged, 2)))

for column, name in enumerate(("old", "new", "old_judge", "new_judge"), start=1):
    with open(HERE / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["id", "score"])
        writer.writerows((row[0], row[column]) for row in rows)
