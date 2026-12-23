"""The example's own checks: python -m pytest"""

import json
import shutil
from pathlib import Path

import decide
import make_data
import plan
import pytest

import osel

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def scored(tmp_path_factory):
    """All four runs, scored once for the whole file."""
    folder_with_runs = tmp_path_factory.mktemp("scored")
    for folder in ("pilot", "full"):
        for version in ("v1", "v2"):
            run = osel.run_evaluation(osel.load_config(ROOT / folder / f"prompt_{version}.yaml"))
            osel.save_run(run, folder_with_runs / "runs" / f"{folder}_{version}.json")
    return folder_with_runs


@pytest.fixture
def runs(scored, tmp_path, monkeypatch):
    shutil.copytree(scored, tmp_path, dirs_exist_ok=True)
    monkeypatch.chdir(tmp_path)


def test_committed_data_is_what_make_data_writes(tmp_path):
    make_data.main(tmp_path)
    for path in sorted(tmp_path.rglob("*.jsonl")):
        assert path.read_bytes() == (ROOT / path.relative_to(tmp_path)).read_bytes()


def test_plan_then_switch(runs, capsys):
    plan.main(["--gap", "0.05", "--questions", "700"])
    assert "20.0% disagreement     658 questions" in capsys.readouterr().out
    assert decide.main(["runs/full_v1.json", "runs/full_v2.json"]) == 0
    out = capsys.readouterr().out
    assert "DECISION: switch to v2." in out
    assert "Old: full-prompt-v1 (72.0% right). New: full-prompt-v2 (77.7% right)." in out


def test_no_clear_gain_keeps_v1(runs, capsys):
    plan.main(["--gap", "0.05", "--questions", "40"])
    assert decide.main(["runs/pilot_v1.json", "runs/pilot_v2.json"]) == 0
    out = capsys.readouterr().out
    assert "DECISION: keep v1." in out and "does not show" in out


def test_run_that_does_not_match_the_plan_is_refused(runs, capsys):
    plan.main(["--gap", "0.05", "--questions", "700"])
    assert json.loads(Path("plan.json").read_text(encoding="utf-8"))["questions"] == 700
    assert decide.main(["runs/pilot_v1.json", "runs/pilot_v2.json"]) == 2
    assert "STOP" in capsys.readouterr().out


def test_decide_without_a_plan(runs, capsys):
    assert decide.main(["runs/full_v1.json", "runs/full_v2.json"]) == 2
    assert "no plan.json" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("gap", "questions", "message"),
    [
        ("5", "700", "for 5 points write --gap 0.05"),
        ("0", "700", "between 0 and 1"),
        ("-0.05", "700", "between 0 and 1"),
        ("nan", "700", "between 0 and 1"),
        ("0.05", "0", "--questions must be 1 or more"),
    ],
)
def test_plan_refuses_bad_numbers(runs, capsys, gap, questions, message):
    with pytest.raises(SystemExit) as stopped:
        plan.main([f"--gap={gap}", f"--questions={questions}"])
    assert stopped.value.code == 2
    assert message in capsys.readouterr().err
    assert not Path("plan.json").exists()
