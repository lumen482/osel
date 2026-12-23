---
title: "Is the new scikit-learn classifier better? Compare two models"
description: "Export predictions from a scikit-learn classifier, score them with osel and compare two models on the same held-out examples."
---

# Evaluate a scikit-learn classifier

Use OSEL's `exact_match` metric to calculate accuracy from predicted class
labels. This guide uses the Iris dataset bundled with scikit-learn and
evaluates a logistic regression model on a stratified, held-out split.

## Train and export predictions

In an environment with OSEL [installed](installation.md), install
scikit-learn with `python -m pip install scikit-learn`. It is only needed to
train the model and produce the two JSONL files.

Save the following as `export_predictions.py` in a new working directory
and run `python export_predictions.py` there.

```python
import json
from pathlib import Path

from sklearn.datasets import load_iris
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split

iris = load_iris()
train_ids, test_ids = train_test_split(
    list(range(len(iris.target))),
    test_size=0.25,
    random_state=42,
    stratify=iris.target,
)
model = LogisticRegression(max_iter=500)
model.fit(iris.data[train_ids], iris.target[train_ids])
predictions = model.predict(iris.data[test_ids])

with Path("data.jsonl").open("w", encoding="utf-8") as dataset, Path(
    "predictions.jsonl"
).open("w", encoding="utf-8") as outputs:
    for row, prediction in zip(test_ids, predictions, strict=True):
        row_id = f"iris-{row:03d}"
        reference = iris.target_names[iris.target[row]].item()
        output = iris.target_names[prediction].item()
        example = {
            "id": row_id,
            "input": dict(zip(iris.feature_names, iris.data[row].tolist(), strict=True)),
            "reference": reference,
        }
        dataset.write(json.dumps(example) + "\n")
        outputs.write(json.dumps({"id": row_id, "output": output}) + "\n")
```

The row ID ties each prediction to its corresponding example. The features
go in the dataset, the true labels go in `reference`, and the predicted
labels go in `output`. OSEL can score a new set of predictions against the
same test dataset as long as the IDs match.

## Score the held-out split

Save this as `config.yaml` next to the two JSONL files.

```yaml
name: iris-logistic-regression
dataset: data.jsonl
predictions: predictions.jsonl
metrics:
  - exact_match
```

Run the dataset validator and score the predictions.

```bash
osel dataset validate data.jsonl
osel eval run config.yaml --output iris-run.json
```

The reported `exact_match` mean is the fraction of test examples whose
predicted class equals the reference. This split has 38 test examples.
For a second model, export another predictions file for those same rows,
score it with the same metric, and use [`osel compare`](statistics.md) to
compare the two run records.
