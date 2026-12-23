"""The gate: compares all recorded scores with the baseline. conftest.py makes it run last."""

import pytest
from regression_gate import ROOT, baseline_problem, build_run, check, load_cases

import osel

BASELINE = ROOT / "baseline.json"
CURRENT = ROOT / "runs" / "current.json"


def test_no_real_regression(request, app_version, scores, show_report):
    if scores.conflict:
        pytest.fail(scores.conflict, pytrace=False)
    if not scores:
        pytest.fail("no test recorded a score; run the whole suite, not only this test", pytrace=False)
    cases = load_cases()
    unknown = sorted(scores.keys() - {case["id"] for case in cases})
    if unknown:
        pytest.fail(f"scores were recorded for unknown case ids, e.g. {unknown[:3]}", pytrace=False)

    current = build_run(cases, scores, name=app_version)
    osel.save_run(current, CURRENT)
    if request.config.getoption("--record-baseline"):
        problem = baseline_problem(current)
        if problem:
            pytest.fail(f"baseline not saved: {problem}", pytrace=False)
        osel.save_run(current, BASELINE)
        average = current.aggregates["score"]["mean"]
        show_report(
            f"Recorded {len(cases)} scores for {app_version} in {BASELINE.name}, average {average:.4f}."
        )
        return
    report, reasons = check(osel.load_run(BASELINE), current)
    show_report(report)
    if reasons:
        pytest.fail("; ".join(reasons), pytrace=False)
