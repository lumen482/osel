"""CLI behavior: help, exit codes, errors, and the complete documented workflow."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from osel.cli import main


def run(argv: list[str], capsys) -> tuple[int, str, str]:
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture
def quickstart(tmp_path: Path, examples_dir: Path) -> Path:
    dst = tmp_path / "qs"
    shutil.copytree(examples_dir / "quickstart", dst)
    return dst


def test_help_and_version(capsys) -> None:
    with pytest.raises(SystemExit) as info:
        main(["--help"])
    assert info.value.code == 0
    assert "Exit codes" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main(["--version"])
    assert "osel" in capsys.readouterr().out


def test_bad_arguments_exit_2(capsys) -> None:
    with pytest.raises(SystemExit) as info:
        main(["compare"])
    assert info.value.code == 2


def test_validate_exit_codes(capsys, fixtures: Path) -> None:
    code, out, _ = run(["dataset", "validate", str(fixtures / "valid.jsonl")], capsys)
    assert code == 0 and out.startswith("VALID")
    code, _, err = run(["dataset", "validate", str(fixtures / "invalid.jsonl")], capsys)
    assert code == 2 and "INVALID" in err and "row 3" in err
    code, out, _ = run(["dataset", "validate", "--json", str(fixtures / "invalid.jsonl")], capsys)
    assert code == 2 and json.loads(out)["valid"] is False
    code, _, err = run(["dataset", "validate", "missing.jsonl"], capsys)
    assert code == 2 and "not found" in err


def test_full_workflow(capsys, quickstart: Path, monkeypatch) -> None:
    """The quickstart, exactly as documented, with known expected results."""
    monkeypatch.chdir(quickstart)
    code, out, _ = run(["eval", "run", "config.yaml", "--output", "baseline.json"], capsys)
    assert code == 0 and "Saved run" in out
    code, out, _ = run(["eval", "run", "config_v2.yaml", "--output", "current.json"], capsys)
    assert code == 0

    base = json.loads(Path("baseline.json").read_text(encoding="utf-8"))
    cur = json.loads(Path("current.json").read_text(encoding="utf-8"))
    assert base["aggregates"]["exact_match"]["mean"] == pytest.approx(0.8)
    assert base["aggregates"]["token_f1"]["mean"] == pytest.approx(0.8)
    assert cur["aggregates"]["exact_match"]["mean"] == pytest.approx(0.6)
    assert cur["aggregates"]["token_f1"]["mean"] == pytest.approx(0.73333, abs=1e-4)

    code, out, _ = run(["run", "list"], capsys)
    assert code == 0 and len(out.strip().splitlines()) == 2
    code, out, _ = run(["run", "show", "latest"], capsys)
    assert code == 0 and "capitals-v2" in out
    code, out, _ = run(["run", "show", base["run_id"], "--json"], capsys)
    assert json.loads(out)["run_id"] == base["run_id"]

    code, out, _ = run(["compare", "baseline.json", "current.json"], capsys)
    assert code == 0 and "DEGRADED" in out

    code, out, _ = run(["report", base["run_id"], "--format", "json"], capsys)
    assert code == 0 and "examples" not in json.loads(out)
    code, out, _ = run(["report", base["run_id"], "--format", "json", "--full"], capsys)
    assert len(json.loads(out)["examples"]) == 10

    code, out, _ = run(["check", "--baseline", "baseline.json", "--current", "current.json"], capsys)
    assert code == 1 and "CHECK FAILED" in out
    code, out, _ = run(
        ["check", "--baseline", "baseline.json", "--current", "current.json", "--tolerance", "0.25"],
        capsys,
    )
    assert code == 0 and "CHECK PASSED" in out
    code, out, _ = run(
        ["check", "--baseline", "baseline.json", "--current", "current.json",
         "--max-drop", "exact_match=0.25", "--max-drop", "token_f1=0.1", "--json"],
        capsys,
    )
    assert code == 0 and json.loads(out)["passed"] is True
    code, out, _ = run(["check", "--baseline", "baseline.json", "--current", "baseline.json"], capsys)
    assert code == 0


def test_report_markdown(capsys, quickstart: Path, monkeypatch) -> None:
    """`osel report --format markdown`: heading, dataset line, table, escaped warnings."""
    monkeypatch.chdir(quickstart)
    code, _, _ = run(["eval", "run", "config.yaml", "-o", "baseline.json"], capsys)
    assert code == 0
    base = json.loads(Path("baseline.json").read_text(encoding="utf-8"))

    code, out, _ = run(["report", base["run_id"], "--format", "markdown"], capsys)
    assert code == 0
    assert out.splitlines()[0] == f"# capitals-v1 ({base['run_id']})"
    assert base["dataset"]["identity"] in out and "10 examples" in out
    assert "| metric | mean | 95% CI | n | errors |" in out
    assert "| exact_match | 0.8000 |" in out

    stored = Path(".osel/runs") / f"{base['run_id']}.json"
    data = json.loads(stored.read_text(encoding="utf-8"))
    data["warnings"] = ["small sample | check before merging"]
    stored.write_text(json.dumps(data), encoding="utf-8")
    code, out, _ = run(["report", base["run_id"], "--format", "markdown"], capsys)
    assert code == 0
    assert "- small sample \\| check before merging" in out


def test_report_markdown_escapes_pipes_in_metric_names() -> None:
    """A pipe inside a metric name must not split the Markdown table row."""
    from osel.record import RunRecord
    from osel.report import render_run_markdown

    record = RunRecord(
        run_id="abc123",
        created_at="2026-11-29T00:00:00",
        name="pipe-test",
        osel_version="0.1.0a1",
        config={},
        dataset={"path": "data.jsonl", "n_examples": 4, "identity": "sha256:deadbeef"},
        metrics={},
        environment={},
        statistics={"confidence": 0.95},
        aggregates={
            "exact|match": {
                "mean": 0.5, "ci_low": 0.0, "ci_high": 1.0,
                "n": 4, "n_errors": 1, "higher_is_better": True,
            }
        },
        examples=[],
        warnings=["a | b"],
    )
    out = render_run_markdown(record)
    assert "| exact\\|match | 0.5000 | [0.0000, 1.0000] | 4 | 1 |" in out
    assert "- a \\| b" in out


def test_missing_baseline_behaviour(capsys, quickstart: Path, monkeypatch) -> None:
    monkeypatch.chdir(quickstart)
    run(["eval", "run", "config.yaml", "-o", "current.json"], capsys)
    code, _, err = run(["check", "--baseline", "nope.json", "--current", "current.json"], capsys)
    assert code == 2 and "baseline not found" in err
    code, _, err = run(
        ["check", "--baseline", "nope.json", "--current", "current.json",
         "--missing-baseline", "warn"],
        capsys,
    )
    assert code == 0 and "WARNING" in err


def test_bad_max_drop_and_incompatible(capsys, quickstart: Path, monkeypatch) -> None:
    monkeypatch.chdir(quickstart)
    run(["eval", "run", "config.yaml", "-o", "a.json"], capsys)
    code, _, err = run(
        ["check", "--baseline", "a.json", "--current", "a.json", "--max-drop", "oops"], capsys
    )
    assert code == 2 and "METRIC=NUMBER" in err
    data = json.loads(Path("a.json").read_text(encoding="utf-8"))
    data["dataset"]["identity"] = "sha256:other"
    Path("b.json").write_text(json.dumps(data), encoding="utf-8")
    code, _, err = run(["compare", "a.json", "b.json"], capsys)
    assert code == 2 and "dataset changed" in err
    code, out, _ = run(["compare", "a.json", "b.json", "--allow-incompatible"], capsys)
    assert code == 0 and "INCOMPATIBLE" in out


def test_internal_error_exit_3(capsys, monkeypatch) -> None:
    import osel.cli as cli

    def boom(args):  # noqa: ANN001
        raise RuntimeError("unexpected")

    monkeypatch.setattr(cli, "cmd_run_list", boom)
    code, _, err = run(["run", "list"], capsys)
    assert code == 3 and "internal error" in err


def test_run_list_json_empty_store(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.chdir(tmp_path)
    code, out, _ = run(["run", "list", "--json"], capsys)
    assert code == 0
    assert json.loads(out) == []


def test_run_list_json_two_runs_oldest_first(capsys, quickstart: Path, monkeypatch) -> None:
    monkeypatch.chdir(quickstart)
    assert run(["eval", "run", "config.yaml", "-o", "baseline.json"], capsys)[0] == 0
    assert run(["eval", "run", "config_v2.yaml", "-o", "current.json"], capsys)[0] == 0
    code, out, _ = run(["run", "list", "--json"], capsys)
    assert code == 0
    rows = json.loads(out)
    assert len(rows) == 2
    assert [row["run_id"] for row in rows] == [
        json.loads(Path("baseline.json").read_text(encoding="utf-8"))["run_id"],
        json.loads(Path("current.json").read_text(encoding="utf-8"))["run_id"],
    ]
    for row in rows:
        assert set(row) == {"run_id", "created_at", "name", "path"}
        record = json.loads(Path(row["path"]).read_text(encoding="utf-8"))
        assert row["name"] == record["name"]
        assert row["created_at"] == record["created_at"]
    assert [row["created_at"] for row in rows] == sorted(row["created_at"] for row in rows)



def test_run_list_shows_name_date_and_unreadable(capsys, tmp_path: Path) -> None:
    """`osel run list` shows id, created_at and name in store order (#25)."""
    store = tmp_path / "runs"
    store.mkdir()
    (store / "20260101T000000-aaaa.json").write_text(
        json.dumps({"run_id": "20260101T000000-aaaa", "created_at": "2026-01-01T00:00:00",
                    "name": "first-run"}), encoding="utf-8")
    (store / "20260102T000000-bbbb.json").write_text(
        json.dumps({"run_id": "20260102T000000-bbbb", "created_at": "2026-01-02T00:00:00",
                    "name": "second-run"}), encoding="utf-8")
    (store / "broken.json").write_text("{not json", encoding="utf-8")
    code, out, _ = run(["--store", str(store), "run", "list"], capsys)
    assert code == 0
    lines = out.strip().splitlines()
    readable = [line for line in lines if "(unreadable)" not in line]
    assert len(readable) == 2
    assert readable[0].startswith("20260101T000000-aaaa") and "first-run" in readable[0]
    assert "2026-01-01T00:00:00" in readable[0]
    assert readable[1].startswith("20260102T000000-bbbb") and "second-run" in readable[1]
    assert any("broken" in line and "(unreadable)" in line for line in lines)

    # --json keeps the same information: a row per run, and an unreadable one
    # is marked instead of being dropped (#25).
    code, out, _ = run(["--store", str(store), "run", "list", "--json"], capsys)
    assert code == 0
    rows = json.loads(out)
    # The store validates the schema, so both hand-written files (which lack
    # it) are marked unreadable rather than crashing the listing.
    # store order: the broken file has no created_at, so it sorts first
    assert rows == [
        {"run_id": "broken", "unreadable": True},
        {"run_id": "20260101T000000-aaaa", "unreadable": True},
        {"run_id": "20260102T000000-bbbb", "unreadable": True},
    ]


def test_module_entry_point(tmp_path: Path) -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "osel", "--version"], capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0 and "osel" in proc.stdout



def test_compare_shows_paired_sample_count(capsys, quickstart: Path, monkeypatch) -> None:
    monkeypatch.chdir(quickstart)
    code, _, _ = run(["eval", "run", "config.yaml", "-o", "baseline.json"], capsys)
    assert code == 0
    dataset = [json.loads(line) for line in Path("data.jsonl").read_text(encoding="utf-8").splitlines()]
    predictions = [
        json.dumps({"id": row["id"], "output": row["reference"]})
        for row in dataset[:-2]
    ]
    Path("partial.jsonl").write_text("\n".join(predictions), encoding="utf-8")
    Path("partial.yaml").write_text(
        "dataset: data.jsonl\npredictions: partial.jsonl\nmetrics: [exact_match, token_f1]\n",
        encoding="utf-8",
    )
    code, _, _ = run(["eval", "run", "partial.yaml", "-o", "current.json"], capsys)
    assert code == 0
    current = json.loads(Path("current.json").read_text(encoding="utf-8"))
    assert current["aggregates"]["exact_match"]["n_errors"] == 2
    code, out, _ = run(["compare", "baseline.json", "current.json"], capsys)
    assert code == 0
    headings = ["metric", "baseline", "current", "delta", "n"]
    assert any(line.split()[:5] == headings for line in out.splitlines())
    metric_row = next(line for line in out.splitlines() if line.strip().startswith("exact_match "))
    assert metric_row.split()[4] == "8"
