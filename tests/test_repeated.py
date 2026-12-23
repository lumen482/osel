"""Repeated runs: compare k baseline runs with k current runs on the same examples."""

from __future__ import annotations

import json
import math

import pytest

import osel
from osel import stats
from osel.cli import main
from osel.errors import IncompatibleRunsError, InvalidInputError
from osel.record import save_run
from osel.repeated import compare_repeated

ROWS = [{"id": f"q{i}", "input": f"x{i}", "reference": "yes"} for i in range(8)]


def run_from(correct: list[int], name: str = "run") -> osel.RunRecord:
    preds = {r["id"]: ("yes" if ok else "no") for r, ok in zip(ROWS, correct, strict=True)}
    return osel.evaluate(ROWS, predictions=preds, metrics=["exact_match"], name=name)


def test_single_run_per_side_matches_the_paired_bootstrap() -> None:
    base = run_from([1, 1, 0, 0, 1, 0, 1, 0])
    cur = run_from([1, 1, 1, 0, 1, 1, 1, 0])
    res = compare_repeated([base], [cur], n_resamples=500, seed=3)
    m = res.metrics[0]
    ref = stats.paired_difference(
        [1, 1, 0, 0, 1, 0, 1, 0], [1, 1, 1, 0, 1, 1, 1, 0], n_resamples=500, seed=3
    )
    assert (m.k_baseline, m.k_current, m.n) == (1, 1, 8)
    assert m.mean_diff == pytest.approx(ref.mean_diff)
    assert (m.ci_low, m.ci_high) == (ref.interval.low, ref.interval.high)
    assert m.se_prediction is None  # needs at least 2 runs per side
    assert m.se_data is None


def test_identical_repeats_have_no_prediction_noise() -> None:
    base = [run_from([1, 0, 1, 0, 1, 0, 1, 0]) for _ in range(3)]
    cur = [run_from([1, 1, 1, 0, 1, 1, 1, 0]) for _ in range(3)]
    m = compare_repeated(base, cur).metrics[0]
    assert m.se_prediction == 0.0
    assert m.se_data == pytest.approx(m.se_total)


def test_prediction_noise_is_separated_from_data_noise() -> None:
    # Baseline always fails. Current flips on every example between its two runs,
    # so the averaged difference is 0.5 everywhere: all variation is prediction noise.
    base = [run_from([0] * 8), run_from([0] * 8)]
    cur = [run_from([1, 0] * 4), run_from([0, 1] * 4)]
    m = compare_repeated(base, cur).metrics[0]
    assert m.mean_diff == pytest.approx(0.5)
    assert m.se_total == pytest.approx(0.0)
    # within-example variance 0.5 (k=2, denominator k-1), averaged over k=2 runs, over n=8.
    assert m.se_prediction == pytest.approx(math.sqrt(0.5 / 2 / 8))
    assert m.se_data == 0.0  # clipped: never negative


def test_runs_on_different_datasets_are_refused() -> None:
    other = osel.evaluate(
        [{"id": "z", "input": "z", "reference": "yes"}],
        predictions={"z": "yes"},
        metrics=["exact_match"],
    )
    with pytest.raises(IncompatibleRunsError):
        compare_repeated([run_from([1] * 8), other], [run_from([1] * 8)])


def test_needs_at_least_one_run_per_side() -> None:
    with pytest.raises(InvalidInputError):
        compare_repeated([], [run_from([1] * 8)])


def test_cli_compare_repeated_json(tmp_path, capsys) -> None:
    paths = []
    for i, correct in enumerate(
        [[1, 0, 1, 0, 1, 0, 1, 0], [1, 0, 0, 0, 1, 0, 1, 0], [1, 1, 1, 0, 1, 1, 1, 0],
         [1, 1, 1, 1, 1, 1, 1, 0]]
    ):
        p = tmp_path / f"r{i}.json"
        save_run(run_from(correct, name=f"r{i}"), p)
        paths.append(str(p))
    code = main(["compare-repeated", "--baseline", paths[0], paths[1],
                 "--current", paths[2], paths[3], "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0
    m = out["metrics"][0]
    assert (m["k_baseline"], m["k_current"], m["n"]) == (2, 2, 8)
    assert m["se_prediction"] is not None


def test_cli_compare_repeated_text(tmp_path, capsys) -> None:
    paths = []
    for i in range(4):
        p = tmp_path / f"r{i}.json"
        save_run(run_from([1, 0, 1, 0, 1, 0, 1, i % 2]), p)
        paths.append(str(p))
    code = main(["compare-repeated", "--baseline", *paths[:2], "--current", *paths[2:]])
    out = capsys.readouterr().out
    assert code == 0
    assert "2 baseline runs" in out
    assert "prediction" in out and "data" in out
