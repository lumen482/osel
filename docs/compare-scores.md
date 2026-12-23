---
title: "Compare two CSV files of eval scores: is the difference real?"
description: "You have a score per question for two models or prompts, in CSV, TSV or JSONL. Three commands tell you whether the difference is larger than the noise."
---

# Compare two files of scores from your own script

Your script already grades each question and writes a score. You have one file for the old version
and one for the new version, and the averages differ. This page tells you whether that difference
is larger than the noise. You do not need a dataset file, a config or a new grader.

!!! note
    `osel import scores` needs osel 0.1.0a7 or newer: `pip install --upgrade --pre osel`. With an older
    version, use [the script below](#without-the-import-command).

## 1. Check your two files

One row per question, with an `id` and a `score`:

```text
id,score
q001,1
q002,1
q003,1
```

- Both files must contain the same questions with the same ids. The order does not matter.
- CSV, TSV, JSON Lines (`{"id": "q001", "score": 1}` on each line) and [JSON](#results-in-a-json-file)
  work. A gzip-compressed file (`.csv.gz`, `.jsonl.gz` and so on) works as it is, within the
  [limits below](#large-gzip-files).
- A score is any number. A column that holds only `true`/`false` or `pass`/`fail` is read as 1 and 0.
- Leave the cell empty if a question was not scored. osel counts it as unscored, never as 0.

## 2. Import both files

```bash
osel import scores old.csv -o old.json
osel import scores new.csv -o new.json
```

Nothing is graded again. osel first says what it read. With the 120 invented pass/fail scores in
[`examples/compare-scores`](https://github.com/orridian/osel/tree/main/examples/compare-scores):

```text
Read old.csv as CSV: 120 rows, one per question, ids from column 'id'
  'score': 120 scored, 0 unscored; higher is better
```

If your columns have other names, or you have several scores per question, name them. For an error, a
cost or a latency, add `--lower-is-better` so that a drop counts as an improvement:

```bash
osel import scores old.csv --id question --score correct --score seconds --lower-is-better seconds -o old.json
```

### Results in a JSON file

A JSON file can be an array of rows. If the rows are inside an object, name their key with `--rows`. If a
score is inside a nested object, join the keys with dots. If one file holds several variants, keep one with
`--where`. For a file like this:

```json
{
  "model": "invented-1",
  "rows": [
    {"question_id": "q001", "mode": "fast", "metrics": {"recall": 0.5}},
    {"question_id": "q001", "mode": "full", "metrics": {"recall": 1.0}},
    {"question_id": "q002", "mode": "fast", "metrics": {"recall": 0.5}},
    {"question_id": "q002", "mode": "full", "metrics": {"recall": 0.5}}
  ]
}
```

import each variant into its own run:

```bash
osel import scores results.json --rows rows --id question_id --score metrics.recall --where mode=fast -o fast.json
osel import scores results.json --rows rows --id question_id --score metrics.recall --where mode=full -o full.json
```

The output says how many rows were kept:

```text
Read results.json as JSON: 2 rows under 'rows', one per question, ids from column 'question_id'
  filter mode = 'fast': 2 rows kept, 2 dropped
  'metrics.recall': 2 scored, 0 unscored; higher is better
```

- **`--where COLUMN=VALUE`** works for every format. Repeat it to add conditions; all must match. The text
  must be exactly the same, including capitals. In JSON, write `true` or `false` for a boolean, the number as
  Python prints it (`3`, `0.5`), and nothing after `=` for `null` or a missing key.
- **Dots:** if any row has a key that is literally `metrics.recall`, osel uses that key in every row.
  Otherwise it follows the path. `--rows` works the same way.
- **Several id columns:** if a question needs, say, a conversation and a turn number, repeat the option:
  `--id conversation --id turn`. The order does not matter, but the column names must be the same in both
  files.
- **Run name:** without `--name`, the filter is added to the run's name, for example `results (mode=fast)`.

osel reads scores that are in the file. If your file holds only the parts of a score, such as a list of
retrieved ids and a list of correct ones, compute the score in your script first.

### Large gzip files

A compressed file is refused if its text is over 64 MiB, or has more than 500,000 lines (CSV, TSV, JSON
Lines) or 1,000,000 JSON objects and arrays. 200,000 rows with a 200-character answer fit, and took about
0.5 GB of memory in our test. The densest files we tried within the limits took 1.6 GB, so import only files
you trust if memory is short. Files that are not compressed have no limit; decompress a larger file yourself.

## 3. Compare

```bash
osel compare old.json new.json --paired-method auto
```

The old run goes first: swapping the two turns every improvement into a drop. The import prints this
command for you in both orders, one for when the run you just imported is the new one and one for the old.

It prints a line naming the two runs, then:

```text
  metric            baseline   current     delta      n             paired 95% CI  result
  score               0.7750    0.7333   -0.0417    120         [-0.1038, 0.0197]  DEGRADED (CI includes 0)
  score: exact paired interval (Newcombe score); flips 9 worse, 4 better; McNemar exact p = 0.2668
```

## 4. Read the answer

- **`delta`** is new minus old. Here the new version scores 4.2 points lower.
- **`paired 95% CI`** is the range of true differences that fits this data: from 10.4 points worse
  to 2.0 points better.
- **`CI includes 0`** means these questions cannot tell the two versions apart. It does not prove
  that they are equally good.
- **`flips 9 worse, 4 better`** counts the questions whose result changed. Only these carry
  information about which version is better.

If the interval does not include 0, the difference is larger than the noise from which questions
you happened to pick. If you tried ten variants and kept the best one, expect some of its lead to
be luck.

### Scores that are not 0 or 1

The same commands work. osel then uses a bootstrap interval, and there are no flips to count. For
`old_judge.csv` and `new_judge.csv` in the same folder:

```text
  metric            baseline   current     delta      n             paired 95% CI  result
  score               0.6375    0.6508   +0.0133    120         [-0.0085, 0.0333]  IMPROVED (CI includes 0)
```

## If something goes wrong

| You see | What to do |
|---|---|
| `no 'id' column` | Name the column that identifies the question with `--id`. If there is none, make your script write one: osel never pairs rows by their order |
| `runs are not comparable` and `dataset changed` | The two files do not contain the same ids. Score both versions on the same questions |
| `id 'q001' appears more than once` | If the file holds several variants, keep one with `--where`. If they are repeated runs, average them first or keep one |
| `this is one JSON object, not one row per question` | Add `--rows` as the message shows |
| `no rows left with mode = 'Fast'` | No row has exactly that text. The message lists some values that exist |
| `column 'score' mixes 'true' (line 2) with '0' (line 3)` | Use one style in the whole column |
| `not a number` | Write a plain number such as `0.85` (not `85%`), or leave the cell empty if it was not scored |
| `line 2 has 3 fields but the header has 2` | A value contains a comma. Write decimals with a point (`0.85`, not `0,85`) and put quotes around text that contains commas |
| `the columns seem to be separated by ';'` | Your spreadsheet saved the file with semicolons. Save it with commas, and decimals with a point |
| `every score is 1` (a warning) | You may have imported the wrong column |
| `its name suggests that lower is better` (a warning) | For a cost, a latency or an error, import again and add `--lower-is-better COLUMN` |
| `the ids are just row numbers` (a warning) | The comparison is only valid if both files list the same questions in the same order. Use a real question id if you can |
| `failed examples 0 -> 1` in the comparison | The new file has one more unscored question. The means cover scored questions only |
| `is not an osel run; it looks like a file of scores` | You gave the file straight to `osel compare`. Run the import command it prints |

osel sees only the ids. If `q001` is a different question in the two files, osel cannot know. The import
warns when the ids are just row numbers; `osel compare` does not repeat that warning.

## Next steps

- **Would more questions help?** `osel power --from-runs old.json new.json` prints, for the files
  above:

    ```text
    With 120 questions and 10.8% disagreement, the exact McNemar test detects a gap of 8.5 points or more with 80% power (alpha=0.05). Smaller true gaps will often look like ties.
    (Estimated from runs: metric score, 13 of 120 questions differ; observed gap -4.2 points.)
    ```

    This works for pass/fail scores only. See [Power](power.md).

- **Fail a build when the new version is worse.** `osel check --baseline old.json --current
  new.json --require-ci --paired-method auto` exits 1 when the drop is larger than the noise, or when
  more questions are unscored than before. See [CI integration](ci-integration.md).
- **From Python:** `osel.import_scores("old.csv")` returns the same run. See the [API](api.md).
- **You can't add a dependency?** [Copy one file](vendor.md) with the same statistics.

## Without the import command

This script does the same comparison with the PyPI release, for CSV and JSON Lines files with `id` and
`score` columns. It is stricter about pass/fail: write `1` and `0`. Save it as `compare_scores.py`:

```python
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
```

```bash
pip install osel
python compare_scores.py old.csv new.csv
```

It prints the same table and saves `old_run.json` and `new_run.json`, which the `osel` commands above
can read. If your columns have other names, change `row["id"]` and `row["score"]`. For an error, a cost
or a latency, set `higher_is_better = False`.
