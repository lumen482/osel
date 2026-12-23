"""Exact power of the two-sided exact McNemar test, and the ``osel power`` command."""

from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

import osel
from osel.cli import main
from osel.record import save_run
from osel.stats import (
    _threshold_cached,
    mcnemar_exact,
    mcnemar_power,
    min_detectable_difference,
    questions_needed,
)

FIX = Path(__file__).parent / "fixtures" / "lm_eval"


def _monte_carlo(n: int, p: float, delta: float, alpha: float, reps: int, seed: int) -> float:
    rng = random.Random(seed)
    q = (1 + delta / p) / 2
    hits = 0
    for _ in range(reps):
        b = c = 0
        for _ in range(n):
            if rng.random() < p:
                if rng.random() < q:
                    b += 1
                else:
                    c += 1
        if mcnemar_exact(b, c) <= alpha:
            hits += 1
    return hits / reps


@pytest.mark.parametrize(
    ("n", "p", "delta"),
    [(164, 0.15, 0.06), (100, 0.3, 0.1), (60, 0.5, 0.0), (300, 0.1, 0.03)],
)
def test_power_matches_monte_carlo(n: int, p: float, delta: float) -> None:
    reps = 4000
    mc = _monte_carlo(n, p, delta, 0.05, reps, seed=n)
    exact = mcnemar_power(n, p, delta)
    se = math.sqrt(max(exact * (1 - exact), 1e-4) / reps)
    assert abs(mc - exact) < 4 * se + 0.005


def test_thresholds_agree_with_mcnemar_exact() -> None:
    for d in range(0, 120):
        k = _threshold_cached(d, __import__("fractions").Fraction(0.05))
        for j in range(d // 2 + 1):
            assert (mcnemar_exact(j, d - j) <= 0.05) == (j <= k), (d, j)


def test_tiny_case_by_enumeration() -> None:
    # n = 2, p = 1: D = 2 always; never rejects at alpha 0.05 (min p-value is 0.5).
    assert mcnemar_power(2, 1.0, 0.5) == 0.0
    # n = 6, p = 1, delta = 1: b = 6 always; p-value 2/64 <= 0.05 -> power 1.
    assert mcnemar_power(6, 1.0, 1.0) == pytest.approx(1.0)


def test_null_power_is_at_most_alpha() -> None:
    for n in (20, 164, 500, 3000):
        for p in (0.05, 0.15, 0.5):
            assert mcnemar_power(n, p, 0.0) <= 0.05 + 1e-12


def test_monotone_in_delta_and_roughly_in_n() -> None:
    ps = [mcnemar_power(500, 0.15, d) for d in (0.0, 0.01, 0.02, 0.04, 0.08, 0.15)]
    assert ps == sorted(ps)
    assert mcnemar_power(2000, 0.15, 0.02) > mcnemar_power(500, 0.15, 0.02)
    assert mcnemar_power(500, 0.15, -0.03) == pytest.approx(mcnemar_power(500, 0.15, 0.03))


def test_invalid_arguments() -> None:
    with pytest.raises(ValueError):
        mcnemar_power(100, 0.05, 0.1)  # |delta| > p_disc
    with pytest.raises(ValueError):
        mcnemar_power(0, 0.1, 0.0)
    with pytest.raises(ValueError):
        mcnemar_power(10, 0.0, 0.0)
    with pytest.raises(ValueError):
        min_detectable_difference(10, 0.1, power=1.0)
    with pytest.raises(ValueError):
        questions_needed(0.0, 0.1)


def test_min_detectable_and_questions_needed_are_consistent() -> None:
    mdd = min_detectable_difference(500, 0.15)
    assert mcnemar_power(500, 0.15, mdd) >= 0.8
    assert mcnemar_power(500, 0.15, mdd - 1e-3) < 0.8
    n = questions_needed(0.03, 0.15)
    assert mcnemar_power(n, 0.15, 0.03) >= 0.8
    assert mcnemar_power(n - 1, 0.15, 0.03) < 0.8
    assert min_detectable_difference(5, 0.15) == math.inf


def test_large_n_is_fast_enough() -> None:
    assert 0 < min_detectable_difference(20000, 0.15) < 0.01


def run(argv: list[str], capsys) -> tuple[int, str, str]:
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_cli_min_gap(capsys) -> None:
    code, out, _ = run(["power", "--questions", "164", "--disagreement", "0.15"], capsys)
    assert code == 0
    assert f"{100 * min_detectable_difference(164, 0.15):.1f} points" in out


def test_cli_questions_needed_json(capsys) -> None:
    code, out, _ = run(["power", "--gap", "0.02", "--disagreement", "0.15", "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    assert data["questions_needed"] == questions_needed(0.02, 0.15)


@pytest.mark.parametrize(
    "argv",
    [
        ["power", "--questions", "100"],
        ["power", "--disagreement", "0.15"],
        ["power", "--questions", "100", "--gap", "0.02", "--disagreement", "0.15"],
        ["power", "--gap", "0.2", "--disagreement", "0.15"],
        ["power", "--questions", "0", "--disagreement", "0.15"],
        ["power", "--questions", "100", "--disagreement", "1.5"],
        ["power", "--questions", "100", "--disagreement", "0.1", "--power", "1"],
    ],
)
def test_cli_invalid_input_exit_2(argv: list[str], capsys) -> None:
    code, _, err = run(argv, capsys)
    assert code == 2
    assert "error:" in err


def test_cli_from_runs(tmp_path: Path, capsys) -> None:
    a = save_run(osel.import_lm_eval(FIX / "samples_toy_baseline.jsonl", metrics=["acc"]),
                 tmp_path / "a.json")
    b = save_run(osel.import_lm_eval(FIX / "samples_toy_current.jsonl", metrics=["acc"]),
                 tmp_path / "b.json")
    code, out, _ = run(["power", "--from-runs", str(a), str(b), "--json"], capsys)
    assert code == 0
    data = json.loads(out)
    est = data["from_runs"]
    assert est["metric"] == "acc"
    assert data["disagreement"] == est["disagreements"] / est["paired_questions"]
    assert data["questions"] == est["paired_questions"]
    code, _, _ = run(["power", "--from-runs", str(a), str(b), "--metric", "nope"], capsys)
    assert code == 2
