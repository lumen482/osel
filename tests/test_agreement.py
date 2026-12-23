"""Agreement statistics (osel agreement), checked against independent reference values.

tests/fixtures/agreement/reference.json was computed with scikit-learn, SciPy and statsmodels by
scripts/agreement_reference.py in a throwaway environment; those libraries are not osel
dependencies. Point estimates must match to 1e-9. Bootstrap intervals use different random
draws, so osel's 20000-resample interval must lie within 0.03 of SciPy's at each end.
"""

from __future__ import annotations

import functools
import json
import math
from pathlib import Path
from typing import Any

import pytest

from osel import stats
from osel.agreement import agreement, infer_kind, load_labels, render_agreement
from osel.cli import main
from osel.errors import InvalidInputError

HERE = Path(__file__).parent
CASES = json.loads((HERE / "fixtures" / "agreement" / "cases.json").read_text(encoding="utf-8"))
REFERENCE = json.loads((HERE / "fixtures" / "agreement" / "reference.json").read_text(encoding="utf-8"))
REF = {r["name"]: r for r in REFERENCE["results"]}
EXAMPLE = HERE.parent / "examples" / "judge-agreement"
TOL = 1e-9
BOOT_TOL = 0.03


def close(x: float | None, y: float | None, tol: float = TOL) -> bool:
    if x is None or y is None:
        return x is None and y is None
    return math.isclose(x, y, rel_tol=0, abs_tol=tol)


def report_for(case: dict[str, Any], n_resamples: int = 1000) -> Any:
    # Zero-padded IDs: osel aligns items in sorted-ID order, which then equals list order.
    return agreement(
        {f"{i:04d}": v for i, v in enumerate(case["a"])},
        {f"{i:04d}": v for i, v in enumerate(case["b"])},
        kind=case["kind"],
        reference="a" if "positive" in case else None,
        positive=case.get("positive"),
        n_resamples=n_resamples,
    )


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_point_estimates_match_reference(case: dict[str, Any]) -> None:
    ref = REF[case["name"]]
    r = report_for(case)
    if "kappa" in ref:
        assert r.categories == ref["categories"]
        assert r.confusion_matrix == ref["confusion_matrix"]
        assert close(r.kappa.estimate, ref["kappa"])
        assert close(r.raw_agreement.estimate, ref["raw_agreement"][0])
        assert close(r.raw_agreement.ci_low, ref["raw_agreement"][1])
        assert close(r.raw_agreement.ci_high, ref["raw_agreement"][2])
    for key in ("sensitivity", "specificity", "ppv", "npv"):
        if key in ref:
            got = getattr(r.reference_check, key)
            if ref[key] is None:
                assert got.estimate is None
            else:
                assert [got.estimate, got.ci_low, got.ci_high] == pytest.approx(ref[key], abs=TOL)
    if "weighted_kappa" in ref:
        assert close(r.weighted_kappa.estimate, ref["weighted_kappa"])
    for key in ("pearson", "spearman", "mean_difference"):
        if key in ref:
            assert close(getattr(r, key).estimate, ref[key])


@functools.cache
def big_report(name: str) -> Any:
    """The 20000-resample report for a case, computed once per test session."""
    return report_for(next(c for c in CASES if c["name"] == name), n_resamples=20000)


BOOT_CASES = [(c, k) for c in CASES for k in REF[c["name"]] if k.endswith("_boot")]


@pytest.mark.parametrize("case,key", BOOT_CASES, ids=[f"{c['name']}-{k}" for c, k in BOOT_CASES])
def test_bootstrap_intervals_agree_with_scipy(case: dict[str, Any], key: str) -> None:
    r = big_report(case["name"])
    est = getattr(r, {"kappa_boot": "kappa"}.get(key, key.removesuffix("_boot")))
    low, high = REF[case["name"]][key]
    assert abs(est.ci_low - low) < BOOT_TOL
    assert abs(est.ci_high - high) < BOOT_TOL
    assert est.n_undefined_resamples == 0


def test_bootstrap_is_deterministic_and_matches_paired_difference() -> None:
    case = next(c for c in CASES if c["name"] == "numeric_ties_n40")
    r1, r2 = report_for(case), report_for(case)
    assert r1.to_dict() == r2.to_dict()
    pd = stats.paired_difference(case["a"], case["b"])
    assert pd is not None and pd.interval is not None
    assert (r1.mean_difference.ci_low, r1.mean_difference.ci_high) == (pd.interval.low, pd.interval.high)
    # Pinned values: changing the resampling scheme must be a deliberate, documented change.
    assert r1.kappa is None
    assert r1.pearson.ci_low == pytest.approx(0.7620115446421347, abs=1e-12)
    assert r1.pearson.ci_high == pytest.approx(0.9120923509979053, abs=1e-12)


def test_edge_cases() -> None:
    perfect = report_for(next(c for c in CASES if c["name"] == "perfect_binary"))
    assert perfect.kappa.estimate == 1.0 and perfect.raw_agreement.estimate == 1.0
    total = report_for(next(c for c in CASES if c["name"] == "total_disagreement"))
    assert total.kappa.estimate == pytest.approx(-1.0)
    const = report_for(next(c for c in CASES if c["name"] == "one_rater_constant"))
    assert const.kappa.estimate == pytest.approx(0.0, abs=1e-12)
    assert const.reference_check.specificity.estimate is None
    assert any("specificity cannot be estimated" in w for w in const.warnings)
    # Both raters constant and identical: kappa undefined, not 1 or 0.
    same = agreement({"x": 1, "y": 1}, {"x": 1, "y": 1})
    assert same.kappa.estimate is None and same.kappa.note
    assert stats.cohen_kappa([1, 1], [1, 1]) is None
    assert stats.pearson([1.0, 1.0], [0.0, 2.0]) is None
    assert stats.pearson([1.0], [2.0]) is None


def test_two_by_two_identity_matches_kappa() -> None:
    """Byrt et al. (1993): kappa = (PABAK - PI^2 + BI^2) / (1 - PI^2 + BI^2)."""
    for case in CASES:
        if case["kind"] != "categorical" or "positive" not in case:
            continue
        t = stats.two_by_two(case["a"], case["b"], case["positive"])
        pi, bi = t.prevalence_index(), t.bias_index()
        den = 1 - pi * pi + bi * bi
        kappa = stats.cohen_kappa(case["a"], case["b"])
        if kappa is not None:
            assert kappa == pytest.approx((t.pabak() - pi * pi + bi * bi) / den, abs=1e-12)


def test_specific_agreement_by_hand() -> None:
    t = stats.TwoByTwo(both_pos=40, a_only=5, b_only=10, both_neg=45)
    assert t.positive_agreement() == pytest.approx(80 / 95)
    assert t.negative_agreement() == pytest.approx(90 / 105)
    assert t.pabak() == pytest.approx(0.7)
    assert t.prevalence_index() == pytest.approx(-0.05)
    assert t.bias_index() == pytest.approx(-0.05)


def test_weighted_kappa_uses_values() -> None:
    # 2 vs 4 on a scale where 3 is unused counts as two steps apart.
    w = stats.kappa_weights([1, 2, 4, 5], "quadratic")
    assert w[1][2] == 4.0
    with pytest.raises(ValueError):
        stats.kappa_weights(["a", "b"], "quadratic")


def test_average_ranks() -> None:
    assert stats.average_ranks([3.0, 1.0, 3.0, 2.0]) == [3.5, 1.0, 3.5, 2.0]


def test_infer_kind() -> None:
    assert infer_kind(["pass", "fail"]) == "categorical"
    assert infer_kind([0, 1, 1]) == "categorical"
    assert infer_kind([1, 2, 5, 3]) == "ordinal"
    assert infer_kind([0.1, 0.5, 0.9]) == "numeric"
    assert infer_kind(list(range(20))) == "numeric"


# --- warnings and alignment -----------------------------------------------------------------


def test_kappa_paradox_and_small_n_warnings() -> None:
    rare = report_for(next(c for c in CASES if c["name"] == "binary_rare_n120"))
    assert any("kappa paradox" in w for w in rare.warnings)
    small = report_for(next(c for c in CASES if c["name"] == "perfect_binary"))
    assert any("only 8 paired items" in w for w in small.warnings)


def test_bias_warning() -> None:
    a = {str(i): 1 if i < 50 else 0 for i in range(100)}
    b = {str(i): 1 if i < 70 else 0 for i in range(100)}
    r = agreement(a, b)
    assert r.binary is not None and r.binary.bias_index == pytest.approx(-0.2)
    assert any("different rates" in w for w in r.warnings)


def test_mismatched_ids_use_intersection() -> None:
    r = agreement({"a": 1, "b": 0, "c": 1}, {"b": 0, "c": 1, "d": 0})
    assert r.n == 2 and r.only_in_a == ["a"] and r.only_in_b == ["d"]
    assert any("only in A" in w for w in r.warnings)
    with pytest.raises(InvalidInputError, match="share no"):
        agreement({"a": 1}, {"b": 1})


def test_invalid_inputs() -> None:
    with pytest.raises(InvalidInputError, match="different label types"):
        agreement({"a": "pass"}, {"a": 1})
    with pytest.raises(InvalidInputError, match="needs --positive"):
        agreement({"a": "pass", "b": "fail"}, {"a": "pass", "b": "pass"}, reference="a")
    with pytest.raises(InvalidInputError, match="not one of the observed labels"):
        agreement({"a": "pass"}, {"a": "pass"}, positive="ok")
    with pytest.raises(InvalidInputError, match="numeric labels"):
        agreement({"a": "x"}, {"a": "y"}, kind="ordinal")
    with pytest.raises(InvalidInputError, match="categorical or ordinal"):
        agreement({"a": 0.5, "b": 0.7}, {"a": 0.4, "b": 0.1}, kind="numeric", reference="a")


# --- loading and CLI ------------------------------------------------------------------------


def test_load_label_formats(tmp_path: Path) -> None:
    obj = tmp_path / "obj.json"
    obj.write_text(json.dumps({"x": True, "y": False, "z": None}), encoding="utf-8")
    ls = load_labels(obj)
    assert ls.labels == {"x": 1, "y": 0} and ls.unlabelled == ["z"]
    arr = tmp_path / "arr.json"
    arr.write_text(json.dumps([{"id": 1, "score": 4}, {"id": 2, "score": 5}]), encoding="utf-8")
    assert load_labels(arr, field_name="score").labels == {"1": 4, "2": 5}
    dup = tmp_path / "dup.jsonl"
    dup.write_text('{"id": "a", "label": 1}\n{"id": "a", "label": 0}\n', encoding="utf-8")
    with pytest.raises(InvalidInputError, match="duplicate id"):
        load_labels(dup)
    nan = tmp_path / "nan.json"
    nan.write_text('{"a": NaN}', encoding="utf-8")
    with pytest.raises(InvalidInputError, match="not finite"):
        load_labels(nan)


def test_load_run_record(make_eval, tmp_path: Path, capsys) -> None:
    cfg = make_eval({"1": "a", "2": "b", "3": "c"}, {"1": "a", "2": "x", "3": "c"})
    out = tmp_path / "run.json"
    assert main(["--store", str(tmp_path / "store"), "eval", "run", str(cfg), "-o", str(out), "--quiet"]) == 0
    capsys.readouterr()
    run = json.loads(out.read_text(encoding="utf-8"))
    metric = next(iter(run["metrics"]))
    ls = load_labels(out, metric=metric)
    assert ls.source == "run" and ls.metric == metric and ls.labels


def run_cli(argv: list[str], capsys) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_cli_worked_example_matches_docs(capsys) -> None:
    a, b = str(EXAMPLE / "human_pass_fail.jsonl"), str(EXAMPLE / "judge_pass_fail.jsonl")
    code, out, _ = run_cli(["agreement", a, b, "--reference", "a", "--positive", "pass"], capsys)
    assert code == 0
    docs = (HERE.parent / "docs" / "judge-agreement.md").read_text(encoding="utf-8")
    for line in out.splitlines():
        assert line in docs, line
    code, out, _ = run_cli(
        ["agreement", str(EXAMPLE / "human_scores.json"), str(EXAMPLE / "judge_scores.json")], capsys
    )
    assert code == 0
    for line in out.splitlines():
        assert line in docs, line


def test_cli_json_and_exit_codes(tmp_path: Path, capsys) -> None:
    a, b = str(EXAMPLE / "human_pass_fail.jsonl"), str(EXAMPLE / "judge_pass_fail.jsonl")
    code, out, _ = run_cli(["agreement", a, b, "--json", "--names", "human", "judge"], capsys)
    data = json.loads(out)
    assert code == 0 and data["a_name"] == "human" and data["n"] == 197
    assert data["only_in_a"] == ["q017", "q118", "q190"]
    assert data["kappa"]["ci_low"] < data["kappa"]["estimate"] < data["kappa"]["ci_high"]
    code, _, err = run_cli(["agreement", a, str(tmp_path / "missing.json")], capsys)
    assert code == 2 and "not found" in err
    code, _, err = run_cli(["agreement", a, b, "--reference", "a"], capsys)
    assert code == 2 and "--positive" in err


def test_render_handles_undefined() -> None:
    text = render_agreement(agreement({"x": 1, "y": 1}, {"x": 1, "y": 1}))
    assert "n/a (undefined" in text


# --- review fixes: undefined resamples, rare labels, duplicates, uneven spacing --------------


def test_many_undefined_resamples_withhold_interval() -> None:
    # 30 items, a single 'fail' on each side: most resamples lose it and kappa is undefined.
    a = {f"{i:02d}": ("fail" if i == 0 else "pass") for i in range(30)}
    b = {f"{i:02d}": ("fail" if i == 0 else "pass") for i in range(30)}
    r = agreement(a, b)
    assert r.kappa.estimate == pytest.approx(1.0)
    assert r.kappa.n_undefined_resamples / r.n_resamples > 0.05
    assert r.kappa.ci_low is None and r.kappa.ci_high is None
    assert r.kappa.ci_note.startswith("no interval")
    assert any("no interval is reported" in w and "%" in w for w in r.warnings)
    assert any(w.startswith("rare label") for w in r.warnings)
    assert r.to_dict()["kappa"]["ci_note"] is not None
    assert "no interval" in render_agreement(r)


def test_few_undefined_resamples_marked_unreliable() -> None:
    # 5 'fail' among 100 items: P(no fail in a resample) = 0.95**100 ~ 0.6%.
    a = {f"{i:03d}": (0 if i < 5 else 1) for i in range(100)}
    b = {f"{i:03d}": (0 if i < 5 else 1) for i in range(100)}
    r = agreement(a, b)
    share = r.kappa.n_undefined_resamples / r.n_resamples
    assert 0 < share <= 0.05
    assert r.kappa.ci_low is not None and r.kappa.ci_note.startswith("unreliable")
    assert any("the interval is unreliable" in w for w in r.warnings)
    assert "unreliable" in render_agreement(r)


def test_rare_label_warning_threshold() -> None:
    a = {f"{i:03d}": (0 if i < 30 else 1) for i in range(100)}
    b = {f"{i:03d}": (0 if i < 30 else 1) for i in range(100)}
    assert not any(w.startswith("rare label") for w in agreement(a, b).warnings)
    b = {f"{i:03d}": (0 if i < 9 else 1) for i in range(100)}
    assert any(w.startswith("rare label") for w in agreement(a, b).warnings)


def test_uneven_levels_warn() -> None:
    a = {str(i): v for i, v in enumerate([1, 2, 5, 1, 2, 5, 2, 1])}
    b = {str(i): v for i, v in enumerate([1, 5, 2, 2, 1, 5, 2, 1])}
    r = agreement(a, b)
    assert r.kind == "ordinal"
    assert any("not evenly spaced" in w for w in r.warnings)
    even = agreement({"x": 1, "y": 2, "z": 3}, {"x": 1, "y": 3, "z": 2})
    assert not any("not evenly spaced" in w for w in even.warnings)


def test_duplicate_keys_and_missing_ids_rejected(tmp_path: Path, capsys) -> None:
    obj = tmp_path / "obj.json"
    obj.write_text('{"a": 1, "b": 0, "a": 0}', encoding="utf-8")
    with pytest.raises(InvalidInputError, match="duplicate key 'a'"):
        load_labels(obj)
    good = tmp_path / "good.json"
    good.write_text('{"a": 1, "b": 0}', encoding="utf-8")
    code, _, err = run_cli(["agreement", str(obj), str(good)], capsys)
    assert code == 2 and "duplicate key" in err
    noid = tmp_path / "noid.jsonl"
    noid.write_text('{"id": null, "label": 1}\n', encoding="utf-8")
    with pytest.raises(InvalidInputError, match="missing or invalid 'id'"):
        load_labels(noid)


def _write_run(path: Path, examples: list[dict[str, Any]]) -> Path:
    run = {
        "schema_version": "1", "run_id": "r", "created_at": "2026-01-01T00:00:00Z", "name": "r",
        "osel_version": "0", "config": {}, "dataset": {}, "environment": {}, "statistics": {},
        "metrics": {"m": {"version": "1", "higher_is_better": True}}, "aggregates": {},
        "examples": examples,
    }
    path.write_text(json.dumps(run), encoding="utf-8")
    return path


def test_run_record_duplicate_or_missing_ids_rejected(tmp_path: Path, capsys) -> None:
    dup = _write_run(
        tmp_path / "dup.json", [{"id": "x", "scores": {"m": 1}}, {"id": "x", "scores": {"m": 0}}]
    )
    with pytest.raises(InvalidInputError, match="duplicate example id 'x'"):
        load_labels(dup)
    code, _, err = run_cli(["agreement", str(dup), str(dup)], capsys)
    assert code == 2 and "duplicate example id" in err
    noid = _write_run(tmp_path / "noid.json", [{"scores": {"m": 1}}])
    with pytest.raises(InvalidInputError, match="missing or invalid 'id'"):
        load_labels(noid)
    ok = _write_run(tmp_path / "ok.json", [{"id": "x", "scores": {"m": 1}}, {"id": "y", "scores": {}}])
    ls = load_labels(ok)
    assert ls.labels == {"x": 1} and ls.unlabelled == ["y"]


def test_two_level_numeric_labels_get_rare_label_warning() -> None:
    a = {f"{i:03d}": (2 if i < 5 else 1) for i in range(100)}
    r = agreement(a, dict(a))
    assert r.kind == "ordinal"
    assert any(w.startswith("rare label") for w in r.warnings)


def test_identical_names_are_disambiguated(tmp_path: Path, capsys) -> None:
    d1, d2 = tmp_path / "x", tmp_path / "y"
    d1.mkdir()
    d2.mkdir()
    for d in (d1, d2):
        (d / "r4.json").write_text(json.dumps({"a": 1, "b": 0}), encoding="utf-8")
    code, out, _ = run_cli(["agreement", str(d1 / "r4.json"), str(d2 / "r4.json")], capsys)
    assert code == 0
    assert "Agreement: r4 #1 (A) vs r4 #2 (B)" in out and "(A) (A)" not in out


@pytest.mark.parametrize("sep", ["\u2028", "\u2029", "\u0085"])
def test_raw_unicode_line_separators_do_not_split_label_rows(tmp_path: Path, sep: str) -> None:
    rows = [{"id": str(i), "label": i % 2, "note": f"a{sep}b"} for i in range(4)]
    path = tmp_path / "labels.jsonl"
    path.write_bytes("\n".join(json.dumps(r, ensure_ascii=False) for r in rows).encode("utf-8"))
    assert len(load_labels(path).labels) == 4


@pytest.mark.parametrize("bad", ["9" * 5000, "[" * 200_000])
@pytest.mark.parametrize("name", ["labels.jsonl", "labels.json"])
def test_hostile_json_is_invalid_input(tmp_path: Path, bad: str, name: str) -> None:
    path = tmp_path / name
    path.write_text('{"id": "a", "label": ' + bad + "}\n", encoding="utf-8")
    with pytest.raises(InvalidInputError):
        load_labels(path)
