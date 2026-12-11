"""`osel eval run --quiet` prints only the saved-run line (#2)."""

import shutil
from pathlib import Path

import pytest

from osel.cli import main


def run(argv: list[str], capsys) -> tuple[int, str, str]:
    code = main(argv)
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def quickstart(tmp_path: Path, examples_dir: Path) -> Path:
    dst = tmp_path / "qs"
    shutil.copytree(examples_dir / "quickstart", dst)
    return dst


def test_eval_run_quiet_prints_only_the_saved_line(capsys, quickstart: Path, monkeypatch) -> None:
    monkeypatch.chdir(quickstart)
    code, out, _ = run(["eval", "run", "config.yaml", "--quiet"], capsys)
    assert code == 0
    lines = out.strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("Saved run ")
    assert "exact_match" not in out


def test_eval_run_quiet_with_output_still_prints_one_line(capsys, quickstart: Path,
                                                          monkeypatch) -> None:
    monkeypatch.chdir(quickstart)
    code, out, _ = run(["eval", "run", "config.yaml", "-o", "run.json", "--quiet"], capsys)
    assert code == 0
    assert len(out.strip().splitlines()) == 1
    assert Path("run.json").is_file()


def test_eval_run_help_advertises_quiet(capsys) -> None:
    with pytest.raises(SystemExit) as info:
        main(["eval", "run", "--help"])
    assert info.value.code == 0
    assert "--quiet" in capsys.readouterr().out
