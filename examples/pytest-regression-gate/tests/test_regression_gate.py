"""Checks of the gate itself, on small made-up scores."""

import copy

import make_data
import pytest
from regression_gate import ROOT, Scores, baseline_problem, build_run, check

CASES = [{"id": f"c{i}", "question": f"q{i}", "expected": "x"} for i in range(100)]
BASELINE = build_run(CASES, {f"c{i}": 1 if i < 80 else 0 for i in range(100)}, "baseline")


def reasons_when(changed, cases=CASES):
    scores = {f"c{i}": 1 if i < 80 else 0 for i in range(100)} | changed
    return check(BASELINE, build_run(cases, {i: s for i, s in scores.items() if s is not None}, "new"))[1]


def test_small_drop_passes():
    assert reasons_when({"c0": 0, "c1": 0, "c2": 0, "c99": 1}) == []


def test_large_drop_fails():
    assert "mean degraded by 0.15" in reasons_when({f"c{i}": 0 for i in range(15)})[0]


def test_case_without_a_score_fails():
    assert "1 more example(s) failed" in reasons_when({"c0": None})[0]


def test_changed_case_needs_a_new_baseline():
    edited = [{**CASES[0], "question": "a different question"}, *CASES[1:]]
    assert "record a new baseline" in reasons_when({}, edited)[0]


GOOD = {f"c{i}": 1 for i in range(100)}


@pytest.mark.parametrize(
    ("scores", "problem"),
    [
        ({i.upper(): s for i, s in GOOD.items()}, "100 of 100 cases"),  # wrong ids
        (dict.fromkeys(GOOD, "pass"), "100 of 100 cases"),  # text instead of numbers
        ({i: float("nan") if n % 2 else 1 for n, i in enumerate(GOOD)}, "50 of 100 cases"),
        ({i: s for i, s in GOOD.items() if i != "c7"}, "1 of 100 cases"),
        (dict.fromkeys(GOOD, 0), "every score is 0"),
    ],
)
def test_unusable_baseline_never_passes(scores, problem):
    baseline = build_run(CASES, scores, "bad baseline")
    assert problem in baseline_problem(baseline)
    for current in (GOOD, dict.fromkeys(GOOD, 0), scores):
        assert "record a new baseline" in check(baseline, build_run(CASES, current, "new"))[1][0]


def as_test(monkeypatch, name):
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"tests/test_x.py::{name} (call)")


@pytest.mark.parametrize("write", [
    lambda scores: scores.__setitem__("c1", 0),
    lambda scores: scores.update({"c1": 0}),
    lambda scores: scores.update(c1=0),
    lambda scores: scores.setdefault("c1", 0),
    lambda scores: scores.__ior__({"c1": 0}),
    lambda scores: scores.pop("c1"),
    lambda scores: scores.clear(),
])
def test_second_test_cannot_score_the_same_case(monkeypatch, write):
    scores = Scores()
    as_test(monkeypatch, "test_answer[c1]")
    scores["c1"] = 1
    as_test(monkeypatch, "test_tone[c1]")
    with pytest.raises(ValueError, match=r"already has a score from .*test_answer\[c1\]"):
        write(scores)
    assert dict(scores) == {"c1": 1}
    assert "test_answer[c1]" in scores.conflict


def test_rerun_of_the_same_test_replaces_its_score(monkeypatch):
    scores = Scores()
    as_test(monkeypatch, "test_answer[c1]")
    scores["c1"] = 0
    scores["c1"] = 1
    scores |= {"c2": 1}
    assert dict(scores) == {"c1": 1, "c2": 1} and scores.conflict is None


def test_baseline_with_cases_cut_out_fails():
    baseline = copy.deepcopy(BASELINE)
    del baseline.examples[50:]
    assert "only 50 of 100 cases" in check(baseline, BASELINE)[1][0]


def test_committed_data_is_what_make_data_writes(tmp_path):
    make_data.main(tmp_path)
    for path in sorted(tmp_path.rglob("*.jsonl")):
        assert path.read_bytes() == (ROOT / path.relative_to(tmp_path)).read_bytes()
