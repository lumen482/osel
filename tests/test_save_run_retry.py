"""Saving over a run file that another program briefly has open (a Windows-only failure)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import osel
from osel import record
from osel.errors import InvalidInputError


class Score:
    name = "score"
    version = "1"
    higher_is_better = True

    def score(self, prediction, example):
        return float(prediction)


def _run(name: str) -> osel.RunRecord:
    return osel.evaluate(
        [{"id": "a", "input": "x"}], predictions={"a": 1}, metrics=[f"{__name__}:Score"], name=name
    )


def _locked(monkeypatch: pytest.MonkeyPatch, failures: int) -> list[float]:
    """Make the first ``failures`` moves fail like a locked file; return the recorded waits."""
    real, waits, left = Path.replace, [], [failures]

    def replace(self: Path, target: Path) -> Path:
        if left[0]:
            left[0] -= 1
            raise PermissionError(5, "Access is denied")
        return real(self, target)

    monkeypatch.setattr(Path, "replace", replace)
    # Swap the name in osel.record only: patching time.sleep itself also records other threads.
    monkeypatch.setattr(record, "time", SimpleNamespace(sleep=waits.append))
    return waits


def test_save_waits_for_a_brief_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "run.json"
    osel.save_run(_run("old"), path)
    waits = _locked(monkeypatch, 3)
    osel.save_run(_run("new"), path)
    assert len(waits) == 3
    assert osel.load_run(path).name == "new"
    assert [p.name for p in tmp_path.iterdir()] == ["run.json"]


def test_lasting_lock_is_a_clear_error_and_keeps_old_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "run.json"
    osel.save_run(_run("old"), path)
    waits = _locked(monkeypatch, 1000)
    with pytest.raises(InvalidInputError, match="open in another program"):
        osel.save_run(_run("new"), path)
    assert sum(waits) < 2.5
    assert osel.load_run(path).name == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["run.json"]


def test_a_temp_file_that_cannot_be_removed_does_not_hide_the_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    def unlink(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError(13, "in use")

    _locked(monkeypatch, 1000)
    monkeypatch.setattr(Path, "unlink", unlink)
    with pytest.raises(InvalidInputError, match="open in another program"):
        osel.save_run(_run("new"), tmp_path / "run.json")


def test_unwritable_location_is_invalid_input(tmp_path: Path):
    (tmp_path / "file").write_text("x", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="cannot write"):
        osel.save_run(_run("new"), tmp_path / "file" / "run.json")


def test_each_save_uses_its_own_temporary_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    seen = []
    real = Path.replace
    monkeypatch.setattr(Path, "replace", lambda self, target: (seen.append(self.name), real(self, target))[1])
    for _ in range(2):
        osel.save_run(_run("new"), tmp_path / "run.json")
    assert len(set(seen)) == 2


def test_temporary_name_does_not_grow_with_the_target_name(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    seen = []
    real = Path.replace
    monkeypatch.setattr(Path, "replace", lambda self, target: (seen.append(self.name), real(self, target))[1])
    osel.save_run(_run("new"), tmp_path / ("a" * 100 + ".json"))
    assert len(seen[0]) < 30
