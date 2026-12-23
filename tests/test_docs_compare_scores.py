"""Keep docs/compare-scores.md and docs/is-my-prompt-better.md in sync with real output."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from osel.stats import mcnemar_exact, newcombe_paired_interval

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "compare-scores"


def _blocks(page: str, language: str) -> list[str]:
    text = (ROOT / "docs" / page).read_text(encoding="utf-8")
    return re.findall(rf"^```{language}\n(.*?)^```$", text, re.MULTILINE | re.DOTALL)


def _run(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        [sys.executable, *args], cwd=cwd, capture_output=True, encoding="utf-8", timeout=60, check=False
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_commands_and_outputs_on_the_page_are_real(tmp_path: Path) -> None:
    cwd = tmp_path / "scores"
    shutil.copytree(EXAMPLE, cwd)
    head, read, filtered, pass_fail, graded = _blocks("compare-scores.md", "text")
    assert (EXAMPLE / "old.csv").read_text(encoding="utf-8").startswith(head)
    page = (ROOT / "docs" / "compare-scores.md").read_text(encoding="utf-8")

    imports, renamed, variants, compare, _script = _blocks("compare-scores.md", "bash")
    outputs = [_run(cwd, "-m", *line.split()) for line in imports.splitlines()]
    assert outputs[0].startswith(read)
    assert pass_fail.rstrip() in _run(cwd, "-m", *compare.split())
    power = _run(cwd, "-m", "osel", "power", "--from-runs", "old.json", "new.json")
    assert all(line in page for line in power.splitlines())

    for name in ("old_judge", "new_judge"):
        _run(cwd, "-m", "osel", "import", "scores", f"{name}.csv", "-o", f"{name}.json")
    judged = _run(cwd, "-m", *compare.replace("old.json new.json", "old_judge.json new_judge.json").split())
    assert graded.rstrip() in judged

    (document,) = _blocks("compare-scores.md", "json")
    (cwd / "results.json").write_text(document, encoding="utf-8")
    outputs = [_run(cwd, "-m", *line.split()) for line in variants.splitlines()]
    assert outputs[0].startswith(filtered)
    assert "+0.2500" in _run(cwd, "-m", "osel", "compare", "fast.json", "full.json")

    (cwd / "old.csv").write_text("question,correct,seconds\nq1,pass,2.5\n", encoding="utf-8")
    assert "'seconds': 1 scored, 0 unscored; lower is better" in _run(cwd, "-m", *renamed.split())


def test_script_on_the_page_gives_the_same_tables(tmp_path: Path) -> None:
    cwd = tmp_path / "scores"
    shutil.copytree(EXAMPLE, cwd)
    (script,) = _blocks("compare-scores.md", "python")
    assert script == (EXAMPLE / "compare_scores.py").read_text(encoding="utf-8")
    _head, _read, _filtered, pass_fail, graded = _blocks("compare-scores.md", "text")
    assert graded.rstrip() in _run(cwd, "compare_scores.py", "old_judge.csv", "new_judge.csv")
    assert pass_fail.rstrip() in _run(cwd, "compare_scores.py", "old.csv", "new.csv")


def test_totals_page_tables() -> None:
    page = (ROOT / "docs" / "is-my-prompt-better.md").read_text(encoding="utf-8")
    for worse, better in [(0, 4), (1, 5), (3, 7), (6, 10)]:
        iv = newcombe_paired_interval(38 - worse, worse, better, 12 - better)
        interval = f"{100 * iv.low:+.1f} to {100 * iv.high:+.1f} points"
        assert f"| {better} | {worse} | 38 to 42 | {interval} | {mcnemar_exact(worse, better):.3f} |" in page
        assert iv.low < 0 < iv.high
    for flips in (6, 8, 10, 15, 20, 30):
        better = next(b for b in range((flips + 1) // 2, flips + 1) if mcnemar_exact(flips - b, b) < 0.05)
        p = mcnemar_exact(flips - better, better)
        assert f"| {flips} | {better} | {flips - better} | {p:.3f} |" in page
    assert mcnemar_exact(0, 5) > 0.05
