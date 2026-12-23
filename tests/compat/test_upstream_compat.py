"""Upstream compatibility: import files written by the latest released upstream tools.

These tests do not run in the normal test suite (marker ``compat``, deselected in pyproject). They
read the files that ``tests/compat/generate.py`` produced in ``$OSEL_COMPAT_DIR/<tool>/`` and check
that ``osel import <tool>`` still reads them correctly:

* every case becomes exactly one example, with unique IDs;
* osel's means equal the upstream tool's own summary of the same run;
* the baseline and current runs share a dataset identity and pair case by case, giving exactly the
  deliberate change built into the suite (3 cases lost, 2 gained).

Without ``OSEL_COMPAT_DIR`` the tests are skipped. ``OSEL_COMPAT_TOOLS`` (comma-separated) lists the
tools whose files must be present; a missing one is then a failure, not a skip (used in CI).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import osel

pytestmark = pytest.mark.compat

TOOLS = ("promptfoo", "lm-eval")


def _tool_dir(tool: str) -> Path:
    root = os.environ.get("OSEL_COMPAT_DIR")
    if not root:
        pytest.skip("OSEL_COMPAT_DIR not set: run tests/compat/generate.py first")
    d = Path(root) / tool
    required = {t.strip() for t in os.environ.get("OSEL_COMPAT_TOOLS", "").split(",") if t.strip()}
    if not (d / "meta.json").is_file():
        if tool in required:
            pytest.fail(f"no generated files for {tool} in {d}")
        pytest.skip(f"no generated files for {tool} in {d}")
    return d


def _meta(d: Path) -> dict[str, Any]:
    meta: dict[str, Any] = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return meta


def _import(tool: str, src: Path, out: Path) -> osel.RunRecord:
    """Run the real CLI (``osel import <tool> FILE -o OUT``) and load the run it wrote."""
    proc = subprocess.run(
        [sys.executable, "-m", "osel", "import", tool, str(src), "-o", str(out), "--json"],
        capture_output=True, text=True, encoding="utf-8",
        cwd=out.parent,  # the run store (.osel/runs) goes in the test's temporary directory
    )
    assert proc.returncode == 0, f"osel import {tool} {src.name} failed:\n{proc.stdout}\n{proc.stderr}"
    return osel.load_run(out)


def _check_rows(rec: osel.RunRecord, n: int) -> None:
    ids = [e["id"] for e in rec.examples]
    assert len(ids) == n, f"expected {n} examples, got {len(ids)}"
    assert len(set(ids)) == n, "example IDs are not unique"


def _check_pairing(base: osel.RunRecord, cur: osel.RunRecord, metric: str, exp: dict[str, int]) -> None:
    assert base.dataset["identity"] == cur.dataset["identity"], "same suite, different dataset identity"
    assert [e["id"] for e in base.examples] == [e["id"] for e in cur.examples]
    comp = osel.compare_runs(base, cur, paired_method="auto")
    m = {r.metric: r for r in comp.metrics}[metric]
    assert (m.discordant_b, m.discordant_c) == (exp["lost"], exp["gained"])
    assert m.delta == pytest.approx((exp["current_pass"] - exp["baseline_pass"]) / exp["n"])


def test_promptfoo(tmp_path: Path) -> None:
    d = _tool_dir("promptfoo")
    meta = _meta(d)
    exp = meta["expected"]
    runs = {}
    for side in ("baseline", "current"):
        src = d / meta[side]
        rec = _import("promptfoo", src, tmp_path / f"{side}.json")
        _check_rows(rec, exp["n"])
        assert rec.config["promptfoo_version"] == meta["version"]
        # osel's means vs promptfoo's own summary of the same file.
        summary = json.loads(src.read_text(encoding="utf-8"))["results"]
        stats = summary["stats"]
        total = stats["successes"] + stats["failures"] + stats["errors"]
        assert total == exp["n"]
        assert rec.aggregates["pass"]["mean"] == pytest.approx(stats["successes"] / total)
        assert rec.aggregates["pass"]["mean"] == pytest.approx(exp[f"{side}_pass"] / exp["n"])
        prompt_metrics = summary["prompts"][0]["metrics"]
        for name in ("accuracy", "brevity"):
            want = prompt_metrics["namedScores"][name] / prompt_metrics["namedScoresCount"][name]
            assert rec.aggregates[name]["mean"] == pytest.approx(want), name
        assert rec.aggregates["accuracy"]["mean"] == pytest.approx(exp[f"{side}_pass"] / exp["n"])
        runs[side] = rec
    _check_pairing(runs["baseline"], runs["current"], "pass", exp)


def test_lm_eval(tmp_path: Path) -> None:
    d = _tool_dir("lm-eval")
    meta = _meta(d)
    exp = meta["expected"]
    runs = {}
    for side in ("baseline", "current"):
        rec = _import("lm-eval", d / meta[side], tmp_path / f"{side}.json")
        _check_rows(rec, exp["n"])
        # osel's mean vs lm-eval's own aggregate in results_<time>.json.
        results = json.loads((d / meta[f"{side}_results"]).read_text(encoding="utf-8"))
        task = results["results"]["osel_compat"]
        assert rec.aggregates["exact_match"]["mean"] == pytest.approx(task["exact_match,none"])
        assert rec.aggregates["exact_match"]["mean"] == pytest.approx(exp[f"{side}_pass"] / exp["n"])
        runs[side] = rec
    _check_pairing(runs["baseline"], runs["current"], "exact_match", exp)
