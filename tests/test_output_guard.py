"""No command may write ``--output`` over one of its own inputs."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

import osel
from osel._outputs import refuse_input_overwrite
from osel.cli import main
from osel.errors import InvalidInputError
from osel.record import RunStore, load_run

ROWS = [{"id": "a", "input": 1, "reference": "y"}, {"id": "b", "input": 2, "reference": "y"}]
IMPORTS = {
    "lm-eval": ("lm_eval/samples_toy_baseline.jsonl", ["--metric", "acc"]),
    "promptfoo": ("promptfoo/results_baseline.json", []),
    "deepeval": ("deepeval/test_run_baseline.json", []),
    "lighteval": ("lighteval/details_toy_gen_2026-12-21T10-00-00.000000.jsonl", []),
}


@pytest.fixture
def store(tmp_path: Path) -> RunStore:
    return RunStore(tmp_path / "store")


def _saved(store: RunStore) -> Path:
    return store.save(osel.evaluate(ROWS, metrics=["exact_match"], predictions={"a": "y", "b": "n"}))


def _refused(argv: list[str], store: RunStore, source: Path, capsys) -> None:
    before, runs = source.read_bytes(), store.list()
    assert main(["--store", str(store.root), *argv]) == 2
    assert "refusing to write" in capsys.readouterr().err
    assert source.read_bytes() == before
    assert store.list() == runs  # refused before anything was saved


def _alias(source: Path, how: str, folder: Path) -> Path:
    """Another name for ``source``."""
    if how == "same":
        return source
    if how == "dotdot":
        return source.parent / ".." / source.parent.name / source.name
    if how == "case":
        other = source.with_name(source.name.swapcase())
        if not other.exists():
            pytest.skip("case-sensitive file system")
        return other
    link = folder / f"alias{source.suffix}"
    try:
        if how == "hardlink":
            os.link(source, link)
        else:
            link.symlink_to(source)
    except OSError as exc:
        pytest.skip(f"cannot create a {how}: {exc}")
    return link


ALIASES = ["same", "dotdot", "case", "hardlink", "symlink"]


@pytest.mark.parametrize("fmt", ["text", "json", "markdown"])
@pytest.mark.parametrize("how", ALIASES)
def test_report_keeps_its_run(tmp_path: Path, store: RunStore, capsys, fmt: str, how: str):
    run = _saved(store)
    out = _alias(run, how, tmp_path)
    _refused(["report", str(run), "--format", fmt, "-o", str(out)], store, run, capsys)
    load_run(run)


@pytest.mark.parametrize("ref", ["latest", "id", "prefix"])
def test_report_keeps_a_run_named_through_the_store(store: RunStore, capsys, ref: str):
    run = _saved(store)
    name = {"latest": "latest", "id": run.stem, "prefix": run.stem[:-3]}[ref]
    _refused(["report", name, "-o", str(run)], store, run, capsys)


def test_report_keeps_its_run_for_a_relative_path(store: RunStore, capsys, monkeypatch):
    run = _saved(store)
    monkeypatch.chdir(run.parent)
    _refused(["report", str(run), "-o", f"./{run.name}"], store, run, capsys)


@pytest.mark.parametrize("which", ["config", "dataset", "predictions"])
@pytest.mark.parametrize("how", ["same", "hardlink"])
def test_eval_run_keeps_its_inputs(
    tmp_path: Path, store: RunStore, make_eval, capsys, which: str, how: str
):
    config = make_eval({"a": "y"}, {"a": "y"})
    source = {
        "config": config,
        "dataset": tmp_path / "data.jsonl",
        "predictions": tmp_path / "pred_t.jsonl",
    }[which]
    _refused(["eval", "run", str(config), "-o", str(_alias(source, how, tmp_path))], store, source, capsys)


@pytest.mark.parametrize("tool", list(IMPORTS))
@pytest.mark.parametrize("how", ALIASES)
def test_imports_keep_their_results_file(
    tmp_path: Path, store: RunStore, fixtures: Path, capsys, tool: str, how: str
):
    fixture, extra = IMPORTS[tool]
    source = tmp_path / Path(fixture).name
    shutil.copy(fixtures / fixture, source)
    out = _alias(source, how, tmp_path)
    _refused(["import", tool, str(source), *extra, "-o", str(out)], store, source, capsys)


def test_an_input_named_like_an_old_temporary_file_is_accepted_and_kept(
    tmp_path: Path, store: RunStore, fixtures: Path
):
    source, out = tmp_path / "out.json.tmp", tmp_path / "out.json"
    shutil.copy(fixtures / IMPORTS["promptfoo"][0], source)
    before = source.read_bytes()
    assert main(["--store", str(store.root), "import", "promptfoo", str(source), "-o", str(out)]) == 0
    assert source.read_bytes() == before
    assert isinstance(json.loads(out.read_text(encoding="utf-8")), dict)
    assert sorted(p.name for p in tmp_path.glob("*.tmp")) == ["out.json.tmp"]  # nothing left behind


def test_unrelated_files_are_still_overwritten(tmp_path: Path, store: RunStore, make_eval, fixtures: Path):
    run = _saved(store)
    out = tmp_path / "old.json"
    s = ["--store", str(store.root)]
    config = make_eval({"a": "y"}, {"a": "y"})
    promptfoo = str(fixtures / IMPORTS["promptfoo"][0])
    for argv in (
        ["report", str(run), "--format", "json"],
        ["eval", "run", str(config)],
        ["import", "promptfoo", promptfoo],
    ):
        out.write_text("old", encoding="utf-8")
        assert main([*s, *argv, "-o", str(out)]) == 0
        assert isinstance(json.loads(out.read_text(encoding="utf-8")), dict)
    copy = tmp_path / "copy.json"  # same content as the input, but a different file
    shutil.copy(run, copy)
    assert main([*s, "report", str(run), "-o", str(copy)]) == 0


def test_a_missing_input_keeps_its_own_error(tmp_path: Path, store: RunStore, capsys):
    missing = str(tmp_path / "missing.json")
    for argv in (["report", missing], ["import", "promptfoo", missing], ["eval", "run", missing]):
        assert main(["--store", str(store.root), *argv, "-o", missing]) == 2
        assert "refusing" not in capsys.readouterr().err


def test_helper_names_the_flag_and_ignores_none(tmp_path: Path):
    f = tmp_path / "a.json"
    f.write_text("{}", encoding="utf-8")
    refuse_input_overwrite(f, [None, tmp_path / "other"])
    with pytest.raises(InvalidInputError, match="--html"):
        refuse_input_overwrite(f, [None, f], flag="--html")
