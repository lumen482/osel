from __future__ import annotations

import copy
import json
from dataclasses import replace

import pytest

from osel.cli import main
from osel.compare import _holm_adjusted, compare_runs, find_regressions
from osel.config import load_config
from osel.errors import IncompatibleRunsError, InvalidInputError
from osel.record import RunRecord, save_run
from osel.runner import run_evaluation

REFS = {f"k{i:02d}": f"v{i}" for i in range(40)}


def _run(make_eval, preds: dict[str, str], name: str, metrics=None) -> RunRecord:
    return run_evaluation(load_config(make_eval(REFS, preds, name=name, metrics=metrics)))


def _with_wrong(n: int) -> dict[str, str]:
    return {k: ("WRONG" if i < n else v) for i, (k, v) in enumerate(REFS.items())}


def test_equal_runs_unchanged(make_eval) -> None:
    a = _run(make_eval, REFS, "a")
    b = _run(make_eval, REFS, "b")
    cmp = compare_runs(a, b)
    assert cmp.compatible
    mc = cmp.metrics[0]
    assert mc.direction == "unchanged" and mc.delta == 0
    assert mc.paired_n == 40 and mc.paired_mean_diff == 0
    assert find_regressions(cmp) == []


def test_improved_and_degraded(make_eval) -> None:
    good, bad = _run(make_eval, _with_wrong(2), "good"), _run(make_eval, _with_wrong(20), "bad")
    worse = compare_runs(good, bad)
    assert worse.metrics[0].direction == "degraded"
    assert worse.metrics[0].ci_excludes_zero is True  # 18/40 flips is clearly not noise
    regs = find_regressions(worse)
    assert len(regs) == 1 and regs[0].metric == "exact_match"
    assert find_regressions(worse, tolerance=0.5) == []
    assert find_regressions(worse, per_metric={"exact_match": 0.5}) == []
    better = compare_runs(bad, good)
    assert better.metrics[0].direction == "improved"
    assert find_regressions(better) == []


def test_require_ci_ignores_noise(make_eval) -> None:
    a, b = _run(make_eval, _with_wrong(0), "a"), _run(make_eval, _with_wrong(1), "b")
    cmp = compare_runs(a, b)
    assert len(find_regressions(cmp)) == 1
    assert find_regressions(cmp, require_ci=True) == []  # one flip in 40: CI includes 0


def test_holm_uses_all_metrics_before_filtering(make_eval) -> None:
    a, b = _run(make_eval, REFS, "a"), _run(make_eval, _with_wrong(20), "b")
    cmp = compare_runs(a, b, paired_method="auto")
    mc = cmp.metrics[0]
    cmp.metrics = [
        replace(mc, metric="borderline", mcnemar_p=0.03),
        replace(mc, metric="improved", mcnemar_p=0.20, delta=0.5, direction="improved"),
        replace(mc, metric="clear", mcnemar_p=0.01),
    ]
    assert _holm_adjusted(cmp.metrics) == pytest.approx(
        {"clear": 0.03, "borderline": 0.06, "improved": 0.20}
    )
    assert [r.metric for r in find_regressions(cmp, require_ci=True)] == ["borderline", "clear"]
    assert [r.metric for r in find_regressions(cmp, require_ci=True, p_adjust="holm")] == ["clear"]
    cmp.confidence = 0.90
    assert len(find_regressions(cmp, require_ci=True, p_adjust="holm")) == 2


def test_holm_step_down_and_strict_cutoff(make_eval) -> None:
    cmp = compare_runs(_run(make_eval, REFS, "a"), _run(make_eval, _with_wrong(20), "b"))
    mc = cmp.metrics[0]
    cmp.metrics = [replace(mc, metric=name, mcnemar_p=0.025) for name in ("a", "b")]
    assert _holm_adjusted(cmp.metrics) == {"a": 0.05, "b": 0.05}
    assert not find_regressions(cmp, require_ci=True, p_adjust="holm")
    with pytest.raises(InvalidInputError, match="require-ci"):
        find_regressions(cmp, p_adjust="holm")
    with pytest.raises(InvalidInputError, match="p_adjust"):
        find_regressions(cmp, require_ci=True, p_adjust="unknown")


@pytest.mark.parametrize("output", [[], ["--json"]])
def test_check_holm_reports_missing_p_values(make_eval, tmp_path, capsys, output) -> None:
    a = save_run(_run(make_eval, REFS, "a"), tmp_path / "a.json")
    b = save_run(_run(make_eval, _with_wrong(20), "b"), tmp_path / "b.json")
    args = ["check", "--baseline", str(a), "--current", str(b), "--require-ci", *output]
    assert main(args) == 1
    default = capsys.readouterr()
    assert main([*args, "--p-adjust", "none"]) == 1
    assert capsys.readouterr() == default
    assert main([*args, "--p-adjust", "holm"]) == 0
    report = capsys.readouterr().out
    assert "exact_match" in report and "no p-value" in report
    if output:
        assert json.loads(report)["comparison"]["metrics"][0]["mcnemar_p"] is None
    assert main([*args, "--paired-method", "auto", "--p-adjust", "holm"]) == 1


def test_holm_keeps_error_and_missing_metric_checks(make_eval) -> None:
    cmp = compare_runs(_run(make_eval, REFS, "a"), _run(make_eval, REFS, "b"))
    cmp.metrics[0].current_n_errors = 1
    cmp.missing_in_current.append("missing")
    regs = find_regressions(cmp, require_ci=True, p_adjust="holm")
    assert [r.metric for r in regs] == ["missing", "exact_match"]


def test_lower_is_better_direction(make_eval) -> None:
    refs = {"a": "1", "b": "2"}
    m = ["abs_error"]
    base = run_evaluation(load_config(make_eval(refs, {"a": "1", "b": "2"}, "x", metrics=m)))
    cur = run_evaluation(load_config(make_eval(refs, {"a": "1", "b": "5"}, "y", metrics=m)))
    mc = compare_runs(base, cur).metrics[0]
    assert mc.direction == "degraded" and mc.degradation() == 1.5


def test_changed_dataset_is_incompatible(make_eval) -> None:
    a = _run(make_eval, REFS, "a")
    b = copy.deepcopy(a)
    b.dataset["identity"] = "sha256:different"
    with pytest.raises(IncompatibleRunsError, match="not comparable") as info:
        compare_runs(a, b)
    assert any("dataset changed" in d for d in info.value.details)
    cmp = compare_runs(a, b, allow_incompatible=True)
    assert not cmp.compatible and cmp.metrics[0].paired_ci_low is None


def test_metric_version_change_is_incompatible(make_eval) -> None:
    a = _run(make_eval, REFS, "a")
    b = copy.deepcopy(a)
    b.metrics["exact_match"]["version"] = "2"
    with pytest.raises(IncompatibleRunsError):
        compare_runs(a, b)


def test_missing_metric_is_regression(make_eval) -> None:
    a = _run(make_eval, REFS, "a", metrics=["exact_match", "token_f1"])
    b = _run(make_eval, REFS, "b", metrics=["exact_match"])
    cmp = compare_runs(a, b)
    assert cmp.missing_in_current == ["token_f1"]
    regs = find_regressions(cmp)
    assert [r.metric for r in regs] == ["token_f1"]


def test_same_run_warning(make_eval) -> None:
    a = _run(make_eval, REFS, "a")
    expected = f"baseline and current are the same run ({a.run_id}); nothing was compared"
    same = compare_runs(a, a)
    assert expected in same.warnings
    assert expected in same.to_dict()["warnings"]
    assert find_regressions(same) == []
    other = _run(make_eval, REFS, "b")
    assert other.run_id != a.run_id
    assert not any("same run" in w for w in compare_runs(a, other).warnings)


def test_same_run_warning_in_compare_and_check_output(
    make_eval, tmp_path, monkeypatch, capsys
) -> None:
    def run_cli(argv: list[str]) -> tuple[int, str]:
        code = main(argv)
        return code, capsys.readouterr().out

    a = _run(make_eval, REFS, "a")
    path = save_run(a, tmp_path / "a.json")
    monkeypatch.chdir(tmp_path)
    expected = f"baseline and current are the same run ({a.run_id}); nothing was compared"

    code, out = run_cli(["compare", str(path), str(path)])
    assert code == 0 and expected in out
    code, out = run_cli(["compare", str(path), str(path), "--json"])
    assert code == 0 and expected in json.loads(out)["warnings"]

    code, out = run_cli(["check", "--baseline", str(path), "--current", str(path)])
    assert code == 0 and expected in out
    code, out = run_cli(["check", "--baseline", str(path), "--current", str(path), "--json"])
    assert code == 0 and expected in json.loads(out)["comparison"]["warnings"]
