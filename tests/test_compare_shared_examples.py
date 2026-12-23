"""delta, the label and the regression rule must describe the examples scored in both runs."""

from __future__ import annotations

import random

import pytest

import osel
from osel.compare import compare_runs, find_regressions
from osel.report import render_comparison


class Score:
    name = "score"
    version = "1"
    higher_is_better = True

    def score(self, prediction, example):
        if prediction is None:
            raise ValueError("the system failed on this example")
        return float(prediction)


class Cost(Score):
    higher_is_better = False


def _run(values: list, metric: str = "Score") -> osel.RunRecord:
    data = [{"id": f"q{i}", "input": "x"} for i in range(len(values))]
    predictions = {f"q{i}": v for i, v in enumerate(values)}
    return osel.evaluate(data, predictions=predictions, metrics=[f"{__name__}:{metric}"])


# 10 of the 50 shared examples got worse and none got better, but the baseline failed on 50 others.
BASE = [1] * 25 + [0] * 25 + [None] * 50
CURRENT = [1] * 15 + [0] * 35 + [1] * 50


@pytest.mark.parametrize("method", ["bootstrap", "auto"])
def test_failures_in_the_baseline_cannot_turn_worse_into_improved(method: str):
    cmp = compare_runs(_run(BASE), _run(CURRENT), paired_method=method)
    m = cmp.metrics[0]
    assert (m.direction, m.scored_sets_differ, m.paired_n) == ("degraded", True, 50)
    assert m.delta == pytest.approx(-0.2)
    assert m.paired_mean_diff == pytest.approx(m.delta)
    assert (m.paired_baseline_mean, m.paired_current_mean) == (0.5, pytest.approx(0.3))
    assert (m.baseline_mean, m.current_mean) == (0.5, pytest.approx(0.65))
    assert any("did not score the same examples" in w for w in cmp.warnings)
    for kwargs in ({}, {"require_ci": True}):
        assert [r.metric for r in find_regressions(cmp, **kwargs)] == ["score"]


def test_failures_in_the_current_run_cannot_turn_worse_into_improved():
    cmp = compare_runs(_run([1] * 25 + [0] * 75), _run([1] * 15 + [0] * 10 + [None] * 75))
    assert cmp.metrics[0].direction == "degraded"
    assert find_regressions(cmp, max_new_errors=100)[0].reason.startswith("mean degraded")


def test_lower_is_better():
    m = compare_runs(_run(BASE, "Cost"), _run(CURRENT, "Cost")).metrics[0]
    assert m.direction == "improved" and m.delta == pytest.approx(-0.2)


def test_require_ci_ignores_a_gap_that_is_only_in_unshared_examples():
    # Shared examples got better; the baseline's own mean is high only because of what it failed.
    base = [0] * 40 + [1] * 20 + [1] * 60
    cur = [1] * 20 + [0] * 20 + [1] * 20 + [None] * 60
    cmp = compare_runs(_run(base), _run(cur), paired_method="auto")
    assert cmp.metrics[0].direction == "improved"
    assert not find_regressions(cmp, require_ci=True, max_new_errors=60)


def test_nothing_in_common_is_unknown_and_fails_the_check():
    cmp = compare_runs(_run([1] * 5 + [None] * 5), _run([None] * 5 + [1] * 5))
    m = cmp.metrics[0]
    assert (m.delta, m.direction, m.paired_n) == (None, "unknown", 0)
    assert "no example was scored in both" in find_regressions(cmp)[0].reason


def test_same_count_but_different_examples_is_noticed():
    cmp = compare_runs(_run([1, None, 1, 0]), _run([None, 1, 1, 0]))
    assert cmp.metrics[0].scored_sets_differ and cmp.metrics[0].delta == 0


def test_the_same_failures_in_both_runs_change_nothing():
    m = compare_runs(_run([1, 0, None]), _run([1, 1, None])).metrics[0]
    assert not m.scored_sets_differ
    assert m.delta == m.current_mean - m.baseline_mean


def test_text_shows_the_means_the_delta_came_from():
    text = render_comparison(compare_runs(_run(BASE), _run(CURRENT), paired_method="auto"))
    row = next(line for line in text.splitlines() if line.startswith("  score "))
    assert row.split()[1:4] == ["0.5000", "0.3000", "-0.2000"] and "DEGRADED" in row
    assert "each run's own mean: 0.5000 over 50 -> 0.6500 over 100" in text


@pytest.mark.parametrize("seed", range(40))
def test_label_never_contradicts_the_interval(seed: int):
    rng = random.Random(seed)
    values = [None, 0, 1] if seed % 2 else [None, 0.0, 0.3, 0.7, 1.0]
    base, cur = ([rng.choice(values) for _ in range(60)] for _ in range(2))
    m = compare_runs(_run(base), _run(cur), paired_method="auto").metrics[0]
    pairs = [(b, c) for b, c in zip(base, cur, strict=True) if b is not None and c is not None]
    expected = sum(c - b for b, c in pairs) / len(pairs)
    assert m.delta == pytest.approx(expected) == pytest.approx(m.paired_mean_diff)
    if m.ci_excludes_zero:
        assert m.direction == ("improved" if m.paired_ci_low > 0 else "degraded")


@pytest.mark.parametrize("seed", range(40))
def test_nothing_changes_when_both_runs_scored_the_same_examples(seed: int):
    rng = random.Random(1000 + seed)
    values = [0, 1] if seed % 2 else [0.0, 0.25, 0.6, 1.0]
    failed = set(rng.sample(range(50), rng.choice([0, 0, 7])))
    base, cur = ([None if i in failed else rng.choice(values) for i in range(50)] for _ in range(2))
    cmp = compare_runs(_run(base), _run(cur), paired_method="auto")
    m = cmp.metrics[0]
    # Exactly the difference of the two runs' own means, as before, to the last bit.
    assert m.delta == m.current_mean - m.baseline_mean
    assert not m.scored_sets_differ
    assert not any("did not score the same" in w for w in cmp.warnings)
    drop = m.baseline_mean - m.current_mean
    assert bool(find_regressions(cmp)) == (drop > 1e-9)


def test_tolerance_max_drop_and_holm_use_the_shared_examples():
    cmp = compare_runs(_run(BASE), _run(CURRENT), paired_method="auto")
    assert find_regressions(cmp, tolerance=0.19)
    assert not find_regressions(cmp, tolerance=0.21)
    assert find_regressions(cmp, per_metric={"score": 0.19})
    assert not find_regressions(cmp, per_metric={"score": 0.21})
    assert find_regressions(cmp, require_ci=True, p_adjust="holm")


def test_new_failures_still_fail_the_check_when_the_shared_examples_improved():
    cmp = compare_runs(_run([0] * 20 + [1] * 20), _run([1] * 20 + [None] * 20))
    assert cmp.metrics[0].direction == "improved"
    assert "more example(s) failed" in find_regressions(cmp)[0].reason
    warning = next(w for w in cmp.warnings if "did not score the same" in w)
    assert "baseline scored 40, current 20" in warning


def test_swapped_failures_do_not_fail_the_check_but_are_warned_about():
    """The new-failures rule compares totals. Ten examples newly fail while ten others recover."""
    base = [1] * 80 + [None] * 10 + [1] * 10
    cur = [1] * 80 + [0] * 10 + [None] * 10
    cmp = compare_runs(_run(base), _run(cur))
    assert cmp.metrics[0].direction == "unchanged"
    assert find_regressions(cmp) == []
    assert any("did not score the same examples" in w for w in cmp.warnings)


def test_a_baseline_with_nothing_scored_is_not_a_regression():
    cmp = compare_runs(_run([None] * 4), _run([1] * 4))
    assert cmp.metrics[0].direction == "unknown" and find_regressions(cmp) == []
    row = next(x for x in render_comparison(cmp).splitlines() if x.startswith("  score "))
    assert row.split()[1:4] == ["n/a", "1.0000", "n/a"]


def test_text_keeps_each_own_mean_when_nothing_is_shared():
    cmp = compare_runs(_run([1] * 5 + [None] * 5), _run([None] * 5 + [0] * 5))
    row = next(x for x in render_comparison(cmp).splitlines() if x.startswith("  score "))
    assert row.split()[1:4] == ["1.0000", "0.0000", "n/a"]


def test_compare_repeated_says_when_examples_are_left_out():
    from osel.repeated import compare_repeated

    full, partial = _run([1, 0, 1, 0]), _run([1, None, 1, 0])
    assert any("1 example(s) were not scored" in w for w in compare_repeated([full], [partial]).warnings)
    assert not any("left out" in w for w in compare_repeated([full], [full]).warnings)
