"""Tests for CSV run reports (`render_run_csv` and `osel report --format csv`)."""

from __future__ import annotations

import csv
import io
import json
import shutil
from pathlib import Path

import pytest

from osel.cli import main
from osel.record import RunRecord, save_run
from osel.report import render_run_csv


def _make_record(
    examples: list[dict],
    metrics: dict[str, dict] | None = None,
    aggregates: dict[str, dict] | None = None,
) -> RunRecord:
    return RunRecord(
        run_id="csv-run-1",
        created_at="2026-12-21T00:00:00Z",
        name="csv-test",
        osel_version="0.1.0a4",
        config={},
        dataset={"path": "data.jsonl", "n_examples": len(examples), "identity": "sha256:" + "0" * 64},
        metrics=metrics
        if metrics is not None
        else {
            "exact_match": {"version": "1", "higher_is_better": True},
            "token_f1": {"version": "1", "higher_is_better": True},
        },
        environment={"osel_version": "0.1.0a4", "python_version": "3.12.0", "platform": "test"},
        statistics={"method": "bootstrap", "confidence": 0.95, "bootstrap_samples": 1000, "seed": 0},
        aggregates=aggregates or {},
        examples=examples,
        warnings=[],
    )


def test_render_run_csv_round_trips_scores() -> None:
    record = _make_record(
        [
            {"id": "ex-1", "scores": {"exact_match": 1.0, "token_f1": 0.123456}, "errors": []},
            {"id": "ex-2", "scores": {"exact_match": 0.0, "token_f1": 0.876543}, "errors": []},
        ]
    )
    out = render_run_csv(record)
    rows = list(csv.reader(io.StringIO(out)))

    assert rows == [
        ["id", "exact_match", "token_f1", "errors"],
        ["ex-1", "1.0", "0.123456", "0"],
        ["ex-2", "0.0", "0.876543", "0"],
    ]
    assert float(rows[1][2]) == 0.123456
    assert float(rows[2][2]) == 0.876543
    assert not out.endswith("\n")


def test_render_run_csv_unscored_and_errored_examples() -> None:
    record = _make_record(
        [
            {
                "id": "partial",
                "scores": {"exact_match": 1.0},
                "errors": [
                    {"stage": "score", "type": "ValueError", "message": "boom", "metric": "token_f1"}
                ],
            },
            {
                "id": "all-failed",
                "scores": {},
                "errors": [
                    {"stage": "predict", "type": "RuntimeError", "message": "timeout"},
                    {"stage": "score", "type": "ValueError", "message": "missing"},
                ],
            },
        ]
    )
    rows = list(csv.reader(io.StringIO(render_run_csv(record))))

    assert rows == [
        ["id", "exact_match", "token_f1", "errors"],
        ["partial", "1.0", "", "1"],
        ["all-failed", "", "", "2"],
    ]


def test_render_run_csv_escapes_commas_and_quotes_in_ids() -> None:
    record = _make_record(
        [
            {"id": "row,1", "scores": {"exact_match": 1.0, "token_f1": 0.5}, "errors": []},
            {"id": 'say "hi",2', "scores": {"exact_match": 0.0, "token_f1": 0.25}, "errors": []},
        ]
    )
    rows = list(csv.reader(io.StringIO(render_run_csv(record))))

    assert rows == [
        ["id", "exact_match", "token_f1", "errors"],
        ["row,1", "1.0", "0.5", "0"],
        ['say "hi",2', "0.0", "0.25", "0"],
    ]


def test_render_run_csv_collects_unlisted_metric_columns() -> None:
    record = _make_record(
        examples=[
            {"id": "ex-1", "scores": {"exact_match": 1.0, "extra_metric": 0.75}, "errors": []},
        ],
        metrics={"exact_match": {"version": "1", "higher_is_better": True}},
        aggregates={
            "agg_only": {
                "n": 0,
                "n_errors": 0,
                "mean": None,
                "ci_low": None,
                "ci_high": None,
                "higher_is_better": True,
            }
        },
    )
    rows = list(csv.reader(io.StringIO(render_run_csv(record))))

    assert rows == [
        ["id", "exact_match", "agg_only", "extra_metric", "errors"],
        ["ex-1", "1.0", "", "0.75", "0"],
    ]


def test_cli_report_csv_stdout_and_output_flags(tmp_path: Path, capsys) -> None:
    record = _make_record(
        [
            {"id": "row,1", "scores": {"exact_match": 1.0, "token_f1": 0.123456}, "errors": []},
            {
                "id": 'say "hi",2',
                "scores": {"exact_match": 0.0},
                "errors": [
                    {"stage": "score", "type": "ValueError", "message": "bad", "metric": "token_f1"}
                ],
            },
            {"id": "line1\nline2", "scores": {"exact_match": 1.0, "token_f1": 1.0}, "errors": []},
        ]
    )
    run_path = tmp_path / "run.json"
    save_run(record, run_path)

    code = main(["report", str(run_path), "--format", "csv"])
    captured = capsys.readouterr()
    assert code == 0
    stdout_rows = list(csv.reader(io.StringIO(captured.out)))
    assert stdout_rows == [
        ["id", "exact_match", "token_f1", "errors"],
        ["row,1", "1.0", "0.123456", "0"],
        ['say "hi",2', "0.0", "", "1"],
        ["line1\nline2", "1.0", "1.0", "0"],
    ]

    for flag, fname in (("--output", "out1.csv"), ("-o", "out2.csv")):
        out_path = tmp_path / fname
        code = main(["report", str(run_path), "--format", "csv", flag, str(out_path)])
        captured = capsys.readouterr()
        assert code == 0
        assert f"Report written to {out_path}" in captured.out
        raw_bytes = out_path.read_bytes()
        assert b"\r\r\n" not in raw_bytes
        with out_path.open(encoding="utf-8", newline="") as f:
            file_rows = list(csv.reader(f))
        assert file_rows == stdout_rows


def test_cli_report_other_formats_unchanged(
    tmp_path: Path, examples_dir: Path, monkeypatch, capsys
) -> None:
    qs = tmp_path / "qs"
    shutil.copytree(examples_dir / "quickstart", qs)
    monkeypatch.chdir(qs)

    assert main(["eval", "run", "config.yaml", "-o", "baseline.json"]) == 0
    capsys.readouterr()
    base = json.loads(Path("baseline.json").read_text(encoding="utf-8"))

    assert main(["report", base["run_id"], "--format", "json"]) == 0
    json_out = capsys.readouterr().out
    assert json.loads(json_out)["run_id"] == base["run_id"]
    assert "examples" not in json.loads(json_out)

    assert main(["report", base["run_id"], "--format", "text"]) == 0
    text_out = capsys.readouterr().out
    assert f"Run {base['run_id']}" in text_out

    assert main(["report", base["run_id"], "--format", "markdown"]) == 0
    md_out = capsys.readouterr().out
    assert md_out.splitlines()[0] == f"# capitals-v1 ({base['run_id']})"
    assert "| metric | mean | 95% CI | n | errors |" in md_out

    assert main(["report", base["run_id"], "--format", "csv"]) == 0
    csv_out = capsys.readouterr().out
    rows = list(csv.reader(io.StringIO(csv_out)))
    assert rows[0] == ["id", "exact_match", "token_f1", "errors"]
    assert len(rows) == 1 + len(base["examples"])
    for row, example in zip(rows[1:], base["examples"], strict=True):
        assert row[0] == example["id"]
        assert float(row[1]) == pytest.approx(example["scores"]["exact_match"])
        assert float(row[2]) == pytest.approx(example["scores"]["token_f1"])
        assert row[3] == str(len(example["errors"]))
