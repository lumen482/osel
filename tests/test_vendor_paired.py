"""vendor/osel_paired.py must reproduce osel's numbers exactly and stay standard-library only."""

from __future__ import annotations

import ast
import importlib.util
import math
import random
import sys
from pathlib import Path
from types import ModuleType

import pytest

from osel import stats
from osel.compare import _holm_adjusted

VENDOR = Path(__file__).resolve().parent.parent / "vendor" / "osel_paired.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("osel_paired", VENDOR)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["osel_paired"] = mod  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(mod)
    return mod


vp = _load()


def _random_pair(rng: random.Random) -> tuple[dict[str, int], dict[str, int]]:
    n = rng.choice([1, 2, 3, 5, 10, 30, 100, 164, 500, rng.randint(1, 2000)])
    pa, pb = rng.random(), rng.random()
    ids = [f"q{i:05d}" for i in range(n)]
    a = {k: int(rng.random() < pa) for k in ids}
    b = {k: (a[k] if rng.random() < rng.random() else int(rng.random() < pb)) for k in ids}
    return a, b


# --- file hygiene -------------------------------------------------------------------------------


def test_header_and_version() -> None:
    lines = VENDOR.read_text(encoding="utf-8").splitlines()
    assert lines[0] == (
        "# osel_paired.py — paired significance for eval comparisons (reference implementation)"
    )
    assert lines[1] == (
        "# From OSEL https://github.com/orridian/osel (MIT). "
        "Copy freely; keep this header so others can find updates."
    )
    assert "MIT License" in VENDOR.read_text(encoding="utf-8")
    assert isinstance(vp.VERSION, str) and vp.VERSION.count(".") == 2


def test_imports_only_standard_library() -> None:
    tree = ast.parse(VENDOR.read_text(encoding="utf-8"))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative imports are not allowed"
            assert node.module is not None
            roots.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id != "__import__"
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    assert roots <= allowed, roots - allowed
    assert "osel" not in roots


def test_parses_as_python_39() -> None:
    ast.parse(VENDOR.read_text(encoding="utf-8"), feature_version=(3, 9))
    assert "strict=" not in VENDOR.read_text(encoding="utf-8")  # zip(strict=...) is 3.10+


# --- exact agreement with osel.stats ------------------------------------------------------------


def test_mcnemar_matches_osel_exactly() -> None:
    for b in range(0, 60):
        for c in range(0, 60):
            assert vp.mcnemar_exact(b, c) == stats.mcnemar_exact(b, c)
    rng = random.Random(1)
    for _ in range(200):
        b, c = rng.randint(0, 400), rng.randint(0, 400)
        assert vp.mcnemar_exact(b, c) == stats.mcnemar_exact(b, c)


def test_wilson_and_newcombe_match_osel_exactly() -> None:
    rng = random.Random(2)
    for _ in range(2000):
        cells = [rng.randint(0, rng.choice([3, 20, 400])) for _ in range(4)]
        if sum(cells) == 0:
            continue
        conf = rng.choice([0.8, 0.9, 0.95, 0.99, rng.uniform(0.5, 0.999)])
        iv = stats.newcombe_paired_interval(*cells, confidence=conf)
        assert vp.newcombe_paired_interval(*cells, confidence=conf) == (iv.low, iv.high)
        k, n = cells[0], sum(cells)
        w = stats.wilson(k, n, conf)
        assert vp.wilson(k, n, conf) == (w.low, w.high)


def test_compare_paired_matches_paired_binary_on_random_tables() -> None:
    rng = random.Random(3)
    for _ in range(500):
        a, b = _random_pair(rng)
        conf = rng.choice([0.9, 0.95, 0.99])
        r = vp.compare_paired(a, b, confidence=conf)
        ids = sorted(a)
        ref = stats.paired_binary([a[k] for k in ids], [b[k] for k in ids], confidence=conf)
        assert ref is not None
        assert r.n == ref.n
        assert r.diff == ref.mean_diff
        assert (r.low, r.high) == (ref.interval.low, ref.interval.high)
        assert (r.b, r.c) == (ref.discordant_b, ref.discordant_c)
        assert r.p == ref.mcnemar_p
        assert r.acc_a == sum(a.values()) / r.n and r.acc_b == sum(b.values()) / r.n
        assert r.excludes_zero() == ref.interval.excludes_zero()


def test_holm_matches_osel() -> None:
    from osel.compare import MetricComparison

    rng = random.Random(4)
    for _ in range(300):
        m = rng.randint(1, 12)
        ps = [rng.choice([rng.random(), rng.random() ** 6, 1.0, 0.05]) for _ in range(m)]
        comps = [
            MetricComparison(
                metric=f"m{i}", higher_is_better=True, baseline_mean=None, current_mean=None,
                delta=None, direction="unknown", baseline_n=0, current_n=0,
                baseline_n_errors=0, current_n_errors=0, mcnemar_p=p,
            )
            for i, p in enumerate(ps)
        ]
        ref = _holm_adjusted(comps)
        assert vp.holm(ps) == [ref[f"m{i}"] for i in range(m)]
    assert vp.holm([]) == []


def test_bootstrap_matches_osel_bit_for_bit() -> None:
    rng = random.Random(5)
    for trial in range(60):
        n = rng.choice([2, 5, 31, 200])
        a = {f"x{i}": rng.random() for i in range(n)}
        b = {k: v + rng.gauss(0.05, 0.2) for k, v in a.items()}
        seed, conf, reps = trial, rng.choice([0.9, 0.95]), rng.choice([50, 1000])
        r = vp.paired_bootstrap(a, b, confidence=conf, n_resamples=reps, seed=seed)
        ids = sorted(a)
        ref = stats.paired_difference(
            [a[k] for k in ids], [b[k] for k in ids], confidence=conf, n_resamples=reps, seed=seed
        )
        assert ref is not None and ref.interval is not None
        assert (r.n, r.mean_diff, r.low, r.high) == (
            ref.n, ref.mean_diff, ref.interval.low, ref.interval.high
        )


def test_power_matches_osel_exactly() -> None:
    for n, p, d in [(164, 0.15, 0.087), (500, 0.15, 0.05), (50, 0.3, 0.0), (1000, 0.05, 0.02)]:
        assert vp.mcnemar_power(n, p, d) == stats.mcnemar_power(n, p, d)
    for n, p in [(164, 0.15), (500, 0.15), (5, 0.1)]:
        assert vp.min_detectable_difference(n, p) == stats.min_detectable_difference(n, p)
    assert math.isinf(vp.min_detectable_difference(5, 0.1))


# --- edge cases ---------------------------------------------------------------------------------


def test_no_discordant_pairs() -> None:
    a = {"x": 1, "y": 0, "z": 1}
    r = vp.compare_paired(a, dict(a))
    assert (r.b, r.c, r.p, r.diff) == (0, 0, 1.0, 0.0)
    assert r.low <= 0.0 <= r.high


def test_all_ties_every_cell_one_kind() -> None:
    for v in (0, 1):
        a = {i: v for i in range(40)}
        r = vp.compare_paired(a, dict(a))
        ref = stats.paired_binary(list(a.values()), list(a.values()))
        assert ref is not None
        assert (r.low, r.high, r.p) == (ref.interval.low, ref.interval.high, 1.0)


def test_empty_inputs_refused() -> None:
    with pytest.raises(ValueError, match="no items"):
        vp.compare_paired({}, {})
    with pytest.raises(ValueError, match="no items"):
        vp.paired_bootstrap({}, {})


def test_align_refuses_mismatched_ids_loudly() -> None:
    with pytest.raises(ValueError, match="1 only in a.*1 only in b"):
        vp.align({"a": 1, "s": 0}, {"b": 1, "s": 1})
    ids, xs, ys = vp.align({"a": 1, "s": 0}, {"b": 1, "s": 1}, allow_partial=True)
    assert (ids, xs, ys) == (["s"], [0], [1])
    with pytest.raises(ValueError, match="no item ids in common"):
        vp.align({"a": 1}, {"b": 1}, allow_partial=True)


def test_non_binary_scores_refused() -> None:
    with pytest.raises(ValueError, match="must be 0 or 1"):
        vp.compare_paired({"q": 0.5}, {"q": 1})
    r = vp.compare_paired({"q": True, "r": 0.0}, {"q": 1.0, "r": False})
    assert (r.b, r.c) == (0, 0)


def test_constant_bootstrap_difference() -> None:
    r = vp.paired_bootstrap({"a": 0.25, "b": 0.5}, {"a": 0.75, "b": 1.0})
    assert r.low == r.high == r.mean_diff == 0.5


def test_docs_example_output_is_current(capsys: pytest.CaptureFixture[str]) -> None:
    doc = (VENDOR.parent.parent / "docs" / "vendor.md").read_text(encoding="utf-8")
    code = doc.split("```python\n", 1)[1].split("```", 1)[0]
    expected = doc.split("```text\n", 1)[1].split("```", 1)[0]
    exec(compile(code, "docs/vendor.md", "exec"), {"__name__": "docs_example"})  # noqa: S102
    assert capsys.readouterr().out == expected


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_bootstrap_rejects_non_finite_scores(bad):
    with pytest.raises(ValueError, match="non-finite"):
        vp.paired_bootstrap({"a": 0.5, "b": bad}, {"a": 0.4, "b": 0.3})
