"""Statistical review edge cases (operations/acceleration/statistics/).

Passing tests document *current* behaviour, including behaviour a reviewer may want changed.
Known defects are recorded as strict xfail tests: they fail today and will start "passing"
(and so break the suite) once fixed, forcing the marker to be removed deliberately.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path

import pytest

from osel import stats
from osel.compare import compare_runs, find_regressions
from osel.config import config_from_mapping
from osel.errors import InvalidInputError
from osel.metrics import MetricError, check_score
from osel.record import load_run, save_run
from osel.runner import run_evaluation

NAN = float("nan")
INF = float("inf")


def _ids(n: int) -> list[str]:
    return [f"k{i:03d}" for i in range(n)]


def _run(tmp_path: Path, name: str, outputs: dict[str, str], n: int):
    rows = [{"id": k, "input": k, "reference": "a"} for k in _ids(n)]
    (tmp_path / "data.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (tmp_path / f"{name}.jsonl").write_text(
        "".join(json.dumps({"id": k, "output": v}) + "\n" for k, v in outputs.items()), encoding="utf-8"
    )
    cfg = {"dataset": "data.jsonl", "predictions": f"{name}.jsonl", "metrics": ["exact_match"]}
    return run_evaluation(config_from_mapping(cfg, tmp_path))


# --- NaN / inf -------------------------------------------------------------------------------


@pytest.mark.parametrize("bad", [NAN, INF, -INF])
def test_metric_layer_rejects_non_finite_scores(bad: float) -> None:
    with pytest.raises(MetricError):
        check_score(bad)


def test_stats_layer_propagates_nan_silently() -> None:
    # stats.* does not validate; it relies on check_score upstream.
    iv = stats.bootstrap_mean_ci([1.0, NAN, 0.5])
    # Which bound turns NaN depends on how sorting treats NaN (differs across Python versions).
    assert iv is not None and (math.isnan(iv.low) or math.isnan(iv.high))


def test_stats_layer_all_nan_is_not_treated_as_constant() -> None:
    # nan != nan, so the all-equal shortcut is skipped and the result is a NaN interval.
    iv = stats.bootstrap_mean_ci([NAN, NAN])
    assert iv is not None and math.isnan(iv.low)


def test_stats_layer_opposite_infinities_raise() -> None:
    with pytest.raises(ValueError):
        stats.bootstrap_mean_ci([INF, -INF])


def test_stats_layer_huge_finite_values_overflow() -> None:
    with pytest.raises(OverflowError):
        stats.mean([1e308, 1e308])


def test_compare_rejects_non_finite_scores_in_loaded_run(tmp_path: Path) -> None:
    n = 40
    base = _run(tmp_path, "b", {k: "a" for k in _ids(n)}, n)
    path = save_run(_run(tmp_path, "c", {k: "a" for k in _ids(n)}, n), tmp_path / "c.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["examples"][0]["scores"]["exact_match"] = NAN
    path.write_text(json.dumps(data), encoding="utf-8")  # json.dumps writes NaN literally
    cur = load_run(path)
    with pytest.raises(InvalidInputError, match="non-finite"):
        compare_runs(base, cur)


# --- degenerate samples ----------------------------------------------------------------------


def test_all_equal_scores_give_zero_width_interval() -> None:
    assert stats.bootstrap_mean_ci([0.7] * 50) == stats.Interval(0.7, 0.7, 0.95)


def test_n1_interval_is_the_point() -> None:
    assert stats.bootstrap_mean_ci([0.3]) == stats.Interval(0.3, 0.3, 0.95)
    assert stats.sample_std([0.3]) is None


def test_n1_paired_comparison_is_marked_uninformative(tmp_path: Path) -> None:
    b = _run(tmp_path, "b", {"k000": "a"}, 1)
    c = _run(tmp_path, "c", {"k000": "x"}, 1)
    mc = compare_runs(b, c).metrics[0]
    assert mc.paired_n == 1 and mc.ci_excludes_zero is None and mc.ci_note


def test_n2_bernoulli_interval_spans_observed_range() -> None:
    iv = stats.bootstrap_mean_ci([0.0, 1.0])
    assert (iv.low, iv.high) == (0.0, 1.0)


def test_identical_nonzero_diffs_need_six_pairs_at_95(tmp_path: Path) -> None:
    for n, expect_note in ((5, True), (6, False)):
        d = tmp_path / str(n)
        d.mkdir()
        b = _run(d, "b", {k: "a" for k in _ids(n)}, n)
        c = _run(d, "c", {k: "x" for k in _ids(n)}, n)
        mc = compare_runs(b, c).metrics[0]
        assert (mc.ci_note is not None) is expect_note
        assert mc.ci_excludes_zero is (None if expect_note else True)


# --- mismatched IDs --------------------------------------------------------------------------


def test_disjoint_ids_produce_no_paired_statistics(tmp_path: Path) -> None:
    n = 10
    b = _run(tmp_path, "b", {k: "a" for k in _ids(n)[:5]}, n)
    c = _run(tmp_path, "c", {k: "a" for k in _ids(n)[5:]}, n)
    mc = compare_runs(b, c).metrics[0]
    assert mc.paired_n == 0 and mc.paired_mean_diff is None and mc.ci_excludes_zero is None
    # The two means cover different examples, so there is nothing to compare: not "unchanged".
    assert mc.delta is None and mc.direction == "unknown"


def test_partial_overlap_compares_only_shared_ids(tmp_path: Path) -> None:
    n = 10
    b = _run(tmp_path, "b", {k: "a" for k in _ids(n)}, n)
    c = _run(tmp_path, "c", {k: ("a" if i < 4 else "x") for i, k in enumerate(_ids(n)[:6])}, n)
    mc = compare_runs(b, c).metrics[0]
    assert mc.paired_n == 6
    assert mc.paired_mean_diff == pytest.approx(-2 / 6)
    assert mc.delta == pytest.approx(mc.paired_mean_diff)
    assert (mc.baseline_mean, mc.current_mean) == (1.0, pytest.approx(4 / 6))  # each run's own mean
    # The missing four are caught by the error-count rule, not by the mean.
    assert any("more example" in r.reason for r in find_regressions(compare_runs(b, c)))


def test_paired_difference_rejects_unequal_lengths() -> None:
    with pytest.raises(ValueError):
        stats.paired_difference([1.0], [1.0, 0.0])


# --- confidence and resamples ----------------------------------------------------------------


@pytest.mark.parametrize("conf", [0, 1, -0.5, 1.5, NAN, True])
def test_out_of_range_confidence_rejected(conf: float) -> None:
    with pytest.raises(ValueError):
        stats.bootstrap_mean_ci([0.0, 1.0], confidence=conf)


def test_tiny_confidence_collapses_to_bootstrap_median() -> None:
    iv = stats.bootstrap_mean_ci([0.0, 1.0], confidence=1e-9)
    assert iv.high - iv.low < 1e-6  # zero-ish width, "excludes zero" by construction
    assert iv.excludes_zero() is True


def test_near_one_confidence_reaches_resample_extremes() -> None:
    iv = stats.bootstrap_mean_ci([0.0, 1.0], confidence=1 - 1e-12)
    assert (iv.low, iv.high) == (0.0, 1.0)


def test_single_resample_gives_zero_width_interval() -> None:
    iv = stats.bootstrap_mean_ci([0.0, 1.0, 1.0], n_resamples=1)
    assert iv.low == iv.high


# --- seeds -----------------------------------------------------------------------------------


def test_seed_reproducibility_and_sensitivity() -> None:
    xs = [((i * 37) % 101) / 100 for i in range(80)]  # continuous-ish scores
    assert stats.bootstrap_mean_ci(xs, seed=7) == stats.bootstrap_mean_ci(xs, seed=7)
    a, b = stats.bootstrap_mean_ci(xs, seed=1), stats.bootstrap_mean_ci(xs, seed=2)
    assert a != b
    assert abs(a.low - b.low) < 0.05 and abs(a.high - b.high) < 0.05


def test_discrete_metric_bounds_can_be_seed_invariant() -> None:
    # With 0/1 scores the resampled means lie on a 1/n grid, so different seeds often give
    # identical bounds. Equal bounds across seeds are not evidence of a precise interval.
    xs = [float(i % 3 == 0) for i in range(80)]
    assert stats.bootstrap_mean_ci(xs, seed=1) == stats.bootstrap_mean_ci(xs, seed=2)


# --- performance -----------------------------------------------------------------------------


def test_large_n_runs_in_reasonable_time() -> None:
    xs = [float(i % 2) for i in range(20_000)]
    t = time.perf_counter()
    iv = stats.bootstrap_mean_ci(xs, n_resamples=200)
    assert time.perf_counter() - t < 20  # generous: ~4M draws, pure Python
    assert iv.low < 0.5 < iv.high
