"""Turn per-case scores into osel runs and decide whether the new version really got worse."""

import json
import math
import os
from collections.abc import MutableMapping
from pathlib import Path

import osel
from osel.report import render_comparison

ROOT = Path(__file__).resolve().parent


class RecordedScore:
    """The score your test already gave. osel does not grade anything again."""

    name = "score"
    version = "1"  # change this when you change how your tests score, then record a new baseline
    higher_is_better = True
    worst = 0  # the lowest score a case can get; use 1 for a 1-5 scale

    def score(self, prediction, example):
        return float(prediction)


class Scores(MutableMapping):
    """{case id: score} that accepts one score per case.

    If two tests scored the same case, the last one would silently replace the other, and the gate
    could miss a regression. Running the same test again (a rerun) may replace its own score.
    """

    def __init__(self):
        self._scores = {}
        self._scored_by = {}
        self.conflict = None  # the first refused score; the gate fails on it too

    def _claim(self, case_id):
        test = os.environ.get("PYTEST_CURRENT_TEST", "").rpartition(" ")[0]  # without " (call)"
        first = self._scored_by.setdefault(case_id, test)
        if first != test:
            message = f"{case_id} already has a score from {first}. Record one score per case (see README)."
            self.conflict = self.conflict or message
            raise ValueError(message)

    def __setitem__(self, case_id, score):
        self._claim(case_id)
        self._scores[case_id] = score

    def setdefault(self, case_id, default=None):
        self._claim(case_id)
        return self._scores.setdefault(case_id, default)

    def __ior__(self, other):
        self.update(other)
        return self

    def __getitem__(self, case_id):
        return self._scores[case_id]

    def __delitem__(self, case_id):
        self._claim(case_id)
        del self._scores[case_id]

    def __iter__(self):
        return iter(self._scores)

    def __len__(self):
        return len(self._scores)


def load_cases(path=ROOT / "cases.jsonl"):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def build_run(cases, scores, name):
    """An osel run from {case id: score}. A case without a score counts as a failed case."""
    examples = [{"id": c["id"], "input": c["question"], "reference": c["expected"]} for c in cases]
    return osel.evaluate(
        examples, predictions=scores, metrics=["regression_gate:RecordedScore"], name=name
    )


def baseline_problem(run):
    """Why this run cannot be a baseline, or None. A bad baseline would let every later version pass."""
    scores = run.scores_by_id(RecordedScore.name)
    usable = {i: s for i, s in scores.items() if isinstance(s, (int, float)) and math.isfinite(s)}
    missing = [example["id"] for example in run.examples if example["id"] not in usable]
    if missing:
        return f"{len(missing)} of {len(run.examples)} cases have no finite numeric score, e.g. {missing[:3]}"
    worst = RecordedScore.worst
    if all(score <= worst for score in usable.values()):
        return f"every score is {worst}, the worst possible, so no later version could look worse"
    return None


def check(baseline, current):
    """Return (report text, list of reasons to fail). An empty list means the gate passes."""
    problem = baseline_problem(baseline)
    if problem:
        return f"In the baseline, {problem}.", ["the baseline cannot be used; record a new baseline"]
    try:
        comparison = osel.compare_runs(baseline, current, paired_method="auto")
    except osel.IncompatibleRunsError as exc:
        return str(exc), ["the cases or the scoring changed since the baseline; record a new baseline"]
    # require_ci=True: a lower average only counts if the interval excludes 0.
    regressions = osel.find_regressions(comparison, require_ci=True)
    reasons = [f"{r.metric}: {r.reason}" for r in regressions]
    compared, expected = comparison.metrics[0].paired_n, len(current.examples)
    if compared != expected and not reasons:
        reasons = [f"only {compared} of {expected} cases could be compared with the baseline"]
    return render_comparison(comparison), reasons
