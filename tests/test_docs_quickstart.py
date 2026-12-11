"""Keep the quick-start's literal CLI output in sync with the shipped example."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(cwd: Path, *args: str, expected: int = 0) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "osel", *args],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        timeout=5,
        check=False,
    )
    assert result.returncode == expected, (args, result.returncode, result.stdout, result.stderr)
    return result.stdout


def _output_lines(text: str) -> list[str]:
    # Column widths are presentation; keep words, signs, numbers and punctuation.
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def test_quickstart_documented_cli_output(tmp_path: Path) -> None:
    document = (ROOT / "docs" / "quickstart.md").read_text(encoding="utf-8")
    blocks = re.findall(r"^```text\n(.*?)^```[ \t]*$", document, re.MULTILINE | re.DOTALL)
    assert len(blocks) == 2, "Expected the validation and comparison output blocks"
    validate, compare = blocks

    cwd = tmp_path / "quickstart"
    shutil.copytree(ROOT / "examples" / "quickstart", cwd)
    actual_validation = _output_lines(_run(cwd, "dataset", "validate", "data.jsonl"))
    documented_validation = _output_lines(validate)
    assert len(documented_validation) == 1
    prefix = documented_validation[0]
    assert re.search(r"sha256:[0-9a-f]{8}\.\.\.$", prefix), "Expected an abbreviated SHA-256 digest"
    # The docs display eight hex digits; require those digits plus a full actual digest.
    pattern = re.escape(prefix.removesuffix("...")) + r"[0-9a-f]{56}"
    assert any(re.fullmatch(pattern, line) for line in actual_validation), actual_validation

    _run(cwd, "eval", "run", "config.yaml", "--output", "baseline.json")
    _run(cwd, "eval", "run", "config_v2.yaml", "--output", "current.json")
    actual_compare = _output_lines(_run(cwd, "compare", "baseline.json", "current.json"))
    for line in _output_lines(compare):
        assert line in actual_compare, f"Documented output missing from compare: {line!r}"

    check = ("check", "--baseline", "baseline.json", "--current", "current.json")
    _run(cwd, *check, expected=1)
    _run(cwd, *check, "--tolerance", "0.25")
    _run(cwd, *check, "--require-ci")
