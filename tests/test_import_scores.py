"""Importing one-row-per-question score files (CSV, TSV, JSON Lines), and the hints for raw files."""

from __future__ import annotations

import csv
import gzip
import json
import math
import shlex
import shutil
import threading
from pathlib import Path

import pytest

import osel
from osel.cli import main
from osel.errors import IncompatibleRunsError, InvalidInputError
from osel.importers import _detect
from osel.importers import scores as scores_module

FIX = Path(__file__).parent / "fixtures"


def _file(tmp_path: Path, text: str | bytes, name: str = "s.csv") -> Path:
    p = tmp_path / name
    p.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
    return p


def _scores(rec: osel.RunRecord, metric: str = "score") -> dict[str, float]:
    return rec.scores_by_id(metric)


def _refused(tmp_path: Path, capsys, text: str | bytes, *args: str, name: str = "s.csv") -> str:
    """The CLI exits 2 (never 3), saves nothing, and prints the returned message."""
    store = tmp_path / "store"
    path = _file(tmp_path, text, name)
    assert main(["--store", str(store), "import", "scores", str(path), *args]) == 2
    assert not store.exists()
    err = capsys.readouterr().err
    assert err.startswith("error: ")
    return err


# --- reading ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("s.csv", "id,score\nq1,1\nq2,0.25\n"),
        ("s.CSV", "score,id\n1,q1\n0.25,q2\n"),
        ("s.csv", "id, score\r\nq1, 1\r\nq2, 0.25\r\n"),
        ("s.csv", "\ufeffid,score\r\nq1,1\r\n\r\nq2,0.25"),
        ("s.tsv", "id\tscore\nq1\t1\nq2\t0.25\n"),
        ("s.jsonl", '{"id": "q1", "score": 1}\n\n{"id": "q2", "score": 0.25}\n'),
        ("s.jsonl", '\ufeff{"id": "q1", "score": "1"}\r\n{"id": "q2", "score": 2.5e-1}'),
        ("s.txt", "id\tscore\nq1\t1\nq2\t0.25\n"),
        ("s.txt", "id,score\nq1,1\nq2,0.25\n"),
        ("s.out", '{"id": "q1", "score": 1}\n{"id": "q2", "score": 0.25}\n'),
    ],
)
def test_formats_give_the_same_run(tmp_path: Path, name: str, text: str):
    rec = osel.import_scores(_file(tmp_path, text, name))
    assert _scores(rec) == {"q1": 1.0, "q2": 0.25}
    assert rec.metrics["score"]["higher_is_better"] is True
    expected = osel.import_scores(_file(tmp_path, "id,score\nq1,1\nq2,0.25\n", "ref.csv"))
    assert rec.dataset["identity"] == expected.dataset["identity"]


def test_named_columns_several_metrics_and_direction(tmp_path: Path):
    p = _file(tmp_path, "qid,ok,latency,note\n1,1,3.5,x\n2,0,2.5,y\n")
    rec = osel.import_scores(
        p, id_columns="qid", score_columns=["latency", "ok", "ok"], lower_is_better=["latency"], name="v2"
    )
    assert rec.name == "v2"
    assert {m: v["higher_is_better"] for m, v in rec.metrics.items()} == {"latency": False, "ok": True}
    assert _scores(rec, "latency") == {"1": 3.5, "2": 2.5}
    assert osel.import_scores(p, id_columns="qid", score_columns="ok").aggregates["ok"]["mean"] == 0.5


def test_quoted_newlines_commas_and_very_large_fields(tmp_path: Path):
    limit = csv.field_size_limit()
    big = "x" * (limit + 10)
    text = f'id,answer,score\r\n"a\r\nb","{big}",1\r\n"c,d","say ""hi""",0\r\n'
    rec = osel.import_scores(_file(tmp_path, text))
    assert _scores(rec) == {"a\nb": 1.0, "c,d": 0.0}
    assert csv.field_size_limit() == limit


def test_jsonl_strings_may_hold_unicode_line_separators(tmp_path: Path):
    rec = osel.import_scores(_file(tmp_path, '{"id": "a\u2028b", "score": 1}\n', "s.jsonl"))
    assert _scores(rec) == {"a\u2028b": 1.0}


def test_integer_and_text_ids_match_across_formats(tmp_path: Path):
    a = osel.import_scores(_file(tmp_path, '{"id": 7, "score": 1}\n', "s.jsonl"))
    b = osel.import_scores(_file(tmp_path, "id,score\n7,1\n"))
    assert a.dataset["identity"] == b.dataset["identity"]


# --- true/false and pass/fail ------------------------------------------------------------------


@pytest.mark.parametrize("words", ["True,False,TRUE", "pass,FAIL,Pass", "true,fail,"])
def test_verdict_words_become_1_and_0(tmp_path: Path, words: str):
    a, b, c = words.split(",")
    rec = osel.import_scores(_file(tmp_path, f"id,score\na,{a}\nb,{b}\nc,{c}\n"))
    want = {"a": 1.0, "b": 0.0, "c": 1.0}
    if not c:
        del want["c"]
    assert _scores(rec) == want


def test_json_booleans_become_1_and_0(tmp_path: Path):
    text = '{"id": "a", "score": true}\n{"id": "b", "score": false}\n{"id": "c", "score": null}\n'
    assert _scores(osel.import_scores(_file(tmp_path, text, "s.jsonl"))) == {"a": 1.0, "b": 0.0}


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("s.csv", "id,score\na,true\nb,0\n"),
        ("s.csv", "id,score\na,1\nb,pass\n"),
        ("s.jsonl", '{"id": "a", "score": true}\n{"id": "b", "score": 0.5}\n'),
    ],
)
def test_words_mixed_with_numbers_are_refused(tmp_path: Path, capsys, name: str, text: str):
    assert "mixes" in _refused(tmp_path, capsys, text, name=name)


# --- unscored rows -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("s.csv", "id,score,b\na,1,1\nb,,1\nc,  ,0\nd,0,0\n"),
        ("s.jsonl", '{"id":"a","score":1,"b":1}\n{"id":"b","b":1}\n{"id":"c","score":null,"b":0}\n'
                    '{"id":"d","score":0,"b":0}\n'),
    ],
)
def test_empty_cells_are_unscored_not_zero(tmp_path: Path, capsys, name: str, text: str):
    p = _file(tmp_path, text, name)
    rec = osel.import_scores(p, score_columns=["score", "b"])
    assert _scores(rec) == {"a": 1.0, "d": 0.0}
    agg = rec.aggregates["score"]
    assert (agg["n"], agg["n_errors"], agg["mean"]) == (2, 2, 0.5)
    assert rec.aggregates["b"]["n"] == 4 and rec.dataset["n_examples"] == 4
    store = ["--store", str(tmp_path / "store")]
    assert main([*store, "import", "scores", str(p)]) == 0
    out = capsys.readouterr().out
    assert "4 rows" in out and "2 unscored" in out


def test_new_unscored_rows_fail_a_check(tmp_path: Path, capsys):
    for name, text in (("a", "id,score\nx,1\ny,1\n"), ("b", "id,score\nx,1\ny,\n")):
        osel.save_run(osel.import_scores(_file(tmp_path, text)), tmp_path / f"{name}.json")
    assert main(["check", "--baseline", str(tmp_path / "a.json"), "--current", str(tmp_path / "b.json")]) == 1
    assert "more example(s) failed" in capsys.readouterr().out


# --- refusals ----------------------------------------------------------------------------------


def test_no_id_column_says_how_to_pass_one(tmp_path: Path, capsys):
    for name, text in (("s.csv", "question,score\nq1,1\n"), ("s.jsonl", '{"question": "q1", "score": 1}\n')):
        err = _refused(tmp_path, capsys, text, name=name)
        assert "no 'id' column" in err and "--id" in err and "'question'" in err and "row order" in err


def test_missing_score_column_lists_the_columns(tmp_path: Path, capsys):
    err = _refused(tmp_path, capsys, "id,correct\nq1,1\n")
    assert "no 'score' column" in err and "--score" in err and "'correct'" in err


def test_duplicate_ids(tmp_path: Path, capsys):
    err = _refused(tmp_path, capsys, "id,score\nq1,1\nq2,1\nq1,0\n")
    assert "'q1'" in err and "line 2 and line 4" in err and "average" in err and "keep one" in err
    err = _refused(tmp_path, capsys, '{"id": 1, "score": 1}\n{"id": "1", "score": 0}\n', name="s.jsonl")
    assert "'1'" in err


@pytest.mark.parametrize("value", ["nan", "NaN", "inf", "-Infinity", "1e999"])
def test_non_finite_numbers(tmp_path: Path, capsys, value: str):
    assert "finite" in _refused(tmp_path, capsys, f"id,score\nq1,{value}\n")


@pytest.mark.parametrize("value", ["NaN", "Infinity", "1e999", "1" + "0" * 400, "1" + "0" * 5000])
def test_non_finite_json_numbers(tmp_path: Path, capsys, value: str):
    _refused(tmp_path, capsys, f'{{"id": "q1", "score": {value}}}\n', name="s.jsonl")


@pytest.mark.parametrize("value", ["yes", "0,5", "1_000", "85%", "N/A", "\u0661", "1e200"])
def test_cells_that_are_not_plain_scores(tmp_path: Path, capsys, value: str):
    err = _refused(tmp_path, capsys, f'id,score\nq1,"{value}"\n')
    assert "line 2" in err


@pytest.mark.parametrize("text", ["", "\n\n", "\ufeff", "id,score\n", "id,score\n\n"])
def test_empty_files(tmp_path: Path, capsys, text: str):
    assert "no rows" in _refused(tmp_path, capsys, text)
    if "id" not in text:
        assert "no rows" in _refused(tmp_path, capsys, text, name="s.jsonl")


def test_a_column_without_any_score(tmp_path: Path, capsys):
    assert "no scores" in _refused(tmp_path, capsys, "id,score\nq1,\nq2,\n")


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("s.csv", "id,score\n,1\n", "empty id"),
        ("s.csv", "id,score\nq1,1,0\n", "3 fields"),
        ("s.csv", "id,score\nq1\n", "1 field"),
        ("s.csv", "id,score,score\nq1,1,0\n", "more than one"),
        ("s.csv", 'id,score\nq1,"1\nq2,0\n', "CSV"),
        ("s.csv", "id;score\nq1;1\n", "';'"),
        ("s.csv", "id\tscore\nq1\t1\n", "tab"),
        ("s.csv", "id;score\nq1;0,85\n", "';'"),
        ("s.csv", "id,score\nq1,0,85\n", "3 fields"),
        ("s.csv", b"id,score\nq\xff,1\n", "utf-8"),
        ("s.csv", "id,score\nq1,1\n".encode("utf-16"), "utf-8"),
        ("s.csv", b"\x00\x01PAR1\x00", ""),
        ("s.jsonl", '{"id": "q1", "score": 1}\n{oops\n', "line 2"),
        ("s.jsonl", "[1]\n", "line 1"),
        ("s.jsonl", '[\n{"id": "q1", "score": 1}\n]\n', "one object per line"),
        ("s.json", '[{"id": "q1", "score": 1}, 5]', "row 2"),
        ("s.json", "[]", "no rows"),
        ("s.json", "5", "array"),
        ("s.json", '[\n{"id": "q1" "score": 1}]', "line 2"),
        ("s.json", '[{"id": "q1", "score": 1, "score": 0}]', "more than one"),
        ("s.json", "[" * 100_000, "nested"),
        ("s.jsonl", '{"id": "q1", "score": 1, "score": 0}\n', "more than one"),
        ("s.jsonl", '{"id": null, "score": 1}\n', "id"),
        ("s.jsonl", '{"id": 1.5, "score": 1}\n', "id"),
        ("s.jsonl", '{"id": " ", "score": 1}\n', "empty id"),
        ("s.jsonl", '{"id": "\\ud800", "score": 1}\n', "surrogate"),
        ("s.jsonl", '{"id": "q1", "score": [1]}\n', "line 1"),
        ("s.jsonl", '{"id": "q1", "score": ' + "[" * 900 + "]" * 900 + "}\n", ""),
        ("s.jsonl", '{"id": "q1", "score": ' + "[" * 100_000 + "\n", "nested"),
    ],
)
def test_malformed_input_exits_2(tmp_path: Path, capsys, name: str, text: str | bytes, message: str):
    assert message in _refused(tmp_path, capsys, text, name=name)


def test_bad_arguments(tmp_path: Path, capsys):
    text = "id,score,\nq1,1,5\n"
    assert "--lower-is-better" in _refused(tmp_path, capsys, text, "--lower-is-better", "other")
    assert "both" in _refused(tmp_path, capsys, text, "--id", "score")
    assert "no name" in _refused(tmp_path, capsys, text, "--id", "")
    assert main(["import", "scores", str(tmp_path / "missing.csv")]) == 2
    assert main(["import", "scores", str(tmp_path)]) == 2
    with pytest.raises(InvalidInputError, match="encoding"):
        osel.import_scores(_file(tmp_path, text), encoding="no-such-codec")


def test_output_may_not_overwrite_the_scores(tmp_path: Path, capsys):
    text = "id,score\nq1,1\n"
    path = tmp_path / "s.csv"
    assert "--output" in _refused(tmp_path, capsys, text, "-o", str(path))
    assert path.read_text(encoding="utf-8") == text


# --- what was assumed ----------------------------------------------------------------------------


def test_cli_states_what_it_assumed(tmp_path: Path, capsys):
    p = _file(tmp_path, "id,score,ms\na,pass,3\nb,fail,\n", "old.csv")
    store = ["--store", str(tmp_path / "store")]
    args = [*store, "import", "scores", str(p), "--score", "score", "--score", "ms",
            "--lower-is-better", "ms"]
    assert main([*args, "-o", str(tmp_path / "old.json")]) == 0
    out = capsys.readouterr().out
    assert "Read old.csv as CSV: 2 rows, one per question, ids from column 'id'" in out
    assert "'score': 2 scored, 0 unscored; higher is better; true/false or pass/fail read as 1/0" in out
    assert "'ms': 1 scored, 1 unscored; lower is better" in out
    assert osel.load_run(tmp_path / "old.json").config["importer"] == "scores"
    assert main([*args, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["import"]["rows"] == 2 and data["import"]["id_columns"] == ["id"]
    assert [c["unscored"] for c in data["import"]["score_columns"]] == [0, 1]


def test_imported_run_matches_published_schema(tmp_path: Path):
    jsonschema = pytest.importorskip("jsonschema")
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas" / "run-record-v1.schema.json").read_text(encoding="utf-8"))
    rec = osel.import_scores(_file(tmp_path, "id,score\na,1\nb,\n"))
    jsonschema.Draft202012Validator(schema).validate(json.loads(json.dumps(rec.to_dict())))


# --- comparing -----------------------------------------------------------------------------------


def _run(tmp_path: Path, scores: dict[str, object]) -> osel.RunRecord:
    return osel.import_scores(
        _file(tmp_path, "id,score\n" + "".join(f"{k},{v}\n" for k, v in scores.items()))
    )


def test_row_order_changes_nothing(tmp_path: Path):
    old = {f"q{i}": round(math.sin(i) ** 2, 3) for i in range(40)}
    new = {k: round(math.cos(i) ** 2, 3) for i, k in enumerate(old)}
    a, b = _run(tmp_path, old), _run(tmp_path, new)
    b2 = _run(tmp_path, dict(reversed(new.items())))
    assert b.aggregates == b2.aggregates and b.examples == b2.examples
    one, two = osel.compare_runs(a, b).to_dict(), osel.compare_runs(a, b2).to_dict()
    assert one["metrics"] == two["metrics"]


def test_different_questions_are_incompatible(tmp_path: Path):
    a = _run(tmp_path, {"q1": 1, "q2": 0})
    for other in ({"q1": 1, "q3": 0}, {"q1": 1}):
        with pytest.raises(IncompatibleRunsError, match="dataset changed"):
            osel.compare_runs(a, _run(tmp_path, other))


def test_pass_fail_result_matches_a_hand_calculation(tmp_path: Path):
    # 10 questions: 5 right both times, 1 right -> wrong, 4 wrong -> right, 0 wrong both times.
    old = dict(zip("abcdefghij", [1, 1, 1, 1, 1, 1, 0, 0, 0, 0], strict=True))
    new = dict(zip("jihgfedcba", [1, 1, 1, 1, 0, 1, 1, 1, 1, 1], strict=True))
    (mc,) = osel.compare_runs(_run(tmp_path, old), _run(tmp_path, new), paired_method="auto").metrics
    assert (mc.baseline_mean, mc.current_mean, mc.paired_n) == (0.6, 0.9, 10)
    assert mc.delta == pytest.approx(0.3)
    assert (mc.discordant_b, mc.discordant_c) == (1, 4)
    # Exact McNemar: 2 * P(Binomial(5, 1/2) <= 1) = 2 * (1 + 5) / 32.
    assert mc.mcnemar_p == pytest.approx(0.375)


def test_graded_result_matches_a_hand_calculation(tmp_path: Path):
    a = _run(tmp_path, {"a": 0.2, "b": 0.5, "c": 0.9, "d": 0.4})  # mean 2.0 / 4
    b = _run(tmp_path, {"d": 0.8, "c": 0.6, "b": 0.5, "a": 0.4})  # mean 2.3 / 4
    (mc,) = osel.compare_runs(a, b, paired_method="auto").metrics
    assert mc.baseline_mean == pytest.approx(0.5) and mc.current_mean == pytest.approx(0.575)
    # Per-question differences +0.2, 0, -0.3, +0.4.
    assert mc.paired_mean_diff == pytest.approx(0.075) and mc.direction == "improved"
    assert mc.paired_method == "bootstrap"


# --- ids that are only row numbers ----------------------------------------------------------------


@pytest.mark.parametrize("ids", [["0", "1", "2"], ["1", "2", "3"], [str(i) for i in range(1, 101)]])
def test_row_number_ids_get_one_note(tmp_path: Path, capsys, ids: list[str]):
    p = _file(tmp_path, "id,score\n" + "".join(f"{i},1\n" for i in ids))
    assert main(["--store", str(tmp_path / "store"), "import", "scores", str(p)]) == 0
    assert capsys.readouterr().out.count("just row numbers") == 1
    (note,) = [w for w in osel.import_scores(p).warnings if "just row numbers" in w]
    assert "same questions in the same order" in note
    jsonl = _file(tmp_path, "".join(f'{{"id": {i}, "score": 1}}\n' for i in ids), "s.jsonl")
    assert note in osel.import_scores(jsonl).warnings


@pytest.mark.parametrize(
    "ids", [["2", "1", "3"], ["1", "2", "4"], ["2", "3", "4"], ["q1", "q2"], ["01", "02"], ["1"], ["0"]]
)
def test_other_ids_get_no_row_number_note(tmp_path: Path, ids: list[str]):
    rec = osel.import_scores(_file(tmp_path, "id,score\n" + "".join(f"{i},1\n" for i in ids)))
    assert not any("row numbers" in w for w in rec.warnings)


# --- JSON documents, dotted paths and several id columns -------------------------------------------

ROWS = [{"id": "q1", "score": 1}, {"id": "q2", "score": 0.25}]


@pytest.mark.parametrize("indent", [None, 2])
@pytest.mark.parametrize(
    ("data", "rows"),
    [
        (ROWS, None),
        ({"meta": {"n": 2}, "rows": ROWS}, "rows"),
        ({"results": {"rows": ROWS}, "other": [1]}, "results.rows"),
        ({"a.b": ROWS, "a": {"b": [{"id": "x", "score": 0}]}}, "a.b"),  # a literal key wins
    ],
)
def test_json_documents(tmp_path: Path, data, rows, indent):
    rec = osel.import_scores(_file(tmp_path, json.dumps(data, indent=indent), "s.json"), rows=rows)
    assert _scores(rec) == {"q1": 1.0, "q2": 0.25}
    assert rec.config["format"] == "JSON" and rec.config["rows_path"] == rows


def test_json_lines_named_json_still_work(tmp_path: Path):
    for text in ("\n".join(map(json.dumps, ROWS)), json.dumps(ROWS[0])):
        rec = osel.import_scores(_file(tmp_path, text, "s.json"))
        assert _scores(rec)["q1"] == 1.0


def test_missing_rows_prints_a_command_that_works(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    rows = [{"qid": "a", "arm": "x y", "ok": True}, {"qid": "a", "arm": "z", "ok": False}]
    _file(tmp_path, json.dumps({"meta": {}, "my rows": rows}), "-r.json")
    args = ["import", "scores", "--id", "qid", "--score", "ok", "--where", "arm=x y", "-o", "o.json"]
    assert main([*args, "--", "-r.json"]) == 2
    err = capsys.readouterr().err
    assert "one JSON object" in err
    (command,) = _commands(err)
    assert command[command.index("--rows") + 1] == "my rows"
    assert main(command) == 0
    assert _scores(osel.load_run(tmp_path / "o.json"), "ok") == {"a": 1.0}


def test_rows_errors(tmp_path: Path, capsys):
    two = json.dumps({"a": ROWS, "b": ROWS})
    err = _refused(tmp_path, capsys, two, name="s.json")
    assert "'a', 'b'" in err and "osel import" not in err
    err = _refused(tmp_path, capsys, two, "--rows", "c", name="s.json")
    assert "'c'" in err and "'a', 'b'" in err
    assert "not an array" in _refused(tmp_path, capsys, '{"a": 5}', "--rows", "a", name="s.json")
    assert "--rows" in _refused(tmp_path, capsys, json.dumps(ROWS), "--rows", "a", name="s.json")
    assert "--rows" in _refused(tmp_path, capsys, "id,score\nq1,1\n", "--rows", "a")
    lines = "\n".join(map(json.dumps, ROWS))
    for name in ("s.jsonl", "s.json"):
        assert "--rows" in _refused(tmp_path, capsys, lines, "--rows", "a", name=name)
    # A key from the file is never printed inside a command that a shell could expand.
    err = _refused(tmp_path, capsys, json.dumps({'x" & $(calc)': ROWS}), name="s.json")
    assert not _commands(err)


def test_dotted_columns_follow_nested_objects(tmp_path: Path):
    rows = [
        {"q": {"id": 1}, "metrics": {"recall": 0.5}, "ok.now": True, "ok": {"now": False}},
        {"q": {"id": 2}, "metrics": {"recall": None}, "ok": {"now": True}},
        {"q": {"id": 3}, "metrics": 7, "ok.now": False},
        {"q": {"id": 4}, "metrics": {"recall": 0}},
    ]
    rec = osel.import_scores(
        _file(tmp_path, json.dumps(rows), "s.json"),
        id_columns="q.id", score_columns=["metrics.recall", "ok.now"],
    )
    assert _scores(rec, "metrics.recall") == {"1": 0.5, "4": 0.0}
    # "ok.now" is a literal key in some row, so it is the literal key in every row.
    assert _scores(rec, "ok.now") == {"1": 1.0, "3": 0.0}


def test_dots_in_a_csv_header_are_literal(tmp_path: Path, capsys):
    p = _file(tmp_path, "id,m.r\nq1,1\n")
    assert _scores(osel.import_scores(p, score_columns="m.r"), "m.r") == {"q1": 1.0}
    err = _refused(tmp_path, capsys, '[{"id": "q1", "m": {"r": 1, "s": 2}}]', "--score", "m.x", name="s.json")
    assert "'m.r', 'm.s'" in err


def test_several_id_columns(tmp_path: Path, capsys):
    text = "conv,turn,score\na,1,1\na,2,0\nb,1,1\n"
    rec = osel.import_scores(_file(tmp_path, text), id_columns=["conv", "turn"])
    assert _scores(rec) == {
        '{"conv": "a", "turn": "1"}': 1.0,
        '{"conv": "a", "turn": "2"}': 0.0,
        '{"conv": "b", "turn": "1"}': 1.0,
    }
    assert "repeat --id" in _refused(tmp_path, capsys, text, "--id", "conv")
    split = "x,y,score\na b,c,1\na,b c,0\n"  # joined with a space, these two would be the same
    assert len(_scores(osel.import_scores(_file(tmp_path, split), id_columns=["x", "y"]))) == 2
    assert "empty id" in _refused(tmp_path, capsys, "x,y,score\na,,1\n", "--id", "x", "--id", "y")


def test_the_order_of_id_columns_does_not_change_the_pairs(tmp_path: Path):
    text = "c,t,score\n1,2,1\n2,1,0\n1,1,1\n2,2,0\n"
    p = _file(tmp_path, text)
    one = osel.import_scores(p, id_columns=["c", "t"])
    two = osel.import_scores(p, id_columns=["t", "c"])
    assert _scores(one) == _scores(two) and one.dataset["identity"] == two.dataset["identity"]
    (mc,) = osel.compare_runs(one, two, paired_method="auto").metrics
    assert (mc.discordant_b, mc.discordant_c) == (0, 0)
    # The same texts under other column names are other questions.
    other = osel.import_scores(_file(tmp_path, text.replace("c,t", "a,b"), "o.csv"), id_columns=["a", "b"])
    with pytest.raises(IncompatibleRunsError, match="dataset changed"):
        osel.compare_runs(one, other)


def test_a_summary_with_its_own_id_and_score_is_not_one_question(tmp_path: Path, capsys):
    text = json.dumps({"id": "run-7", "score": 0.5, "rows": ROWS})
    assert "--rows rows" in _refused(tmp_path, capsys, text, name="s.json")
    p = str(_file(tmp_path, text, "s.json"))
    assert main(["compare", p, p]) == 2
    assert "--rows rows" in capsys.readouterr().err
    assert _scores(osel.import_scores(p, rows="rows")) == {"q1": 1.0, "q2": 0.25}


def test_rows_without_any_key_say_so(tmp_path: Path, capsys):
    err = _refused(tmp_path, capsys, "[{}, {}]", name="s.json")
    assert "empty JSON objects" in err and "columns are" not in err


# --- row filter ------------------------------------------------------------------------------------


def test_where_keeps_one_variant(tmp_path: Path, capsys):
    text = "id,arm,split,score\n1,a,t,1\n2,a,t,0\n1,b,t,0\n2,b,t,1\n3,b,u,1\n"
    p = _file(tmp_path, text)
    assert "--where" in _refused(tmp_path, capsys, text)
    args = ["--store", str(tmp_path / "store"), "import", "scores", str(p)]
    out_file = str(tmp_path / "o.json")
    assert main([*args, "--where", "arm=b", "--where", "split=t", "-o", out_file]) == 0
    out = capsys.readouterr().out
    assert "filter arm = 'b' and split = 't': 2 rows kept, 3 dropped" in out
    assert "just row numbers" in out  # checked on the rows that were kept
    rec = osel.load_run(out_file)
    assert _scores(rec) == {"1": 0.0, "2": 1.0}
    assert rec.name == "s (arm=b, split=t)"
    assert osel.import_scores(p, where={"arm": "b"}, name="mine").name == "mine"
    assert main(["run", "show", out_file]) == 0
    assert "filter arm = 'b' and split = 't': 2 rows kept, 3 dropped" in capsys.readouterr().out
    assert main(["run", "show", out_file, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["import"]["rows_dropped"] == 3
    assert main([*args, "--where", "split=u"]) == 0
    assert "1 row kept, 4 dropped" in capsys.readouterr().out
    assert rec.config["where"] == [{"column": "arm", "value": "b"}, {"column": "split", "value": "t"}]
    assert (rec.config["rows"], rec.config["rows_dropped"]) == (2, 3)


@pytest.mark.parametrize(
    ("value", "kept"),
    [("true", "a"), ("3", "b"), ("0.5", "c"), ("", "de"), ("x=y", "f"), ("True", "g"), ("3.0", "h")],
)
def test_where_compares_json_values_as_text(tmp_path: Path, value: str, kept: str):
    values = [True, 3, 0.5, None, "", "x=y", "True", 3.0, [1], {"k": 1}]
    rows = [{"id": i, "v": v, "score": 1} for i, v in zip("abcdefghij", values, strict=True)]
    p = _file(tmp_path, json.dumps(rows), "s.json")
    assert "".join(_scores(osel.import_scores(p, where={"v": value}))) == kept


def test_where_accepts_python_values(tmp_path: Path):
    p = _file(tmp_path, '[{"id": "a", "v": {"w": true}, "score": 1}, {"id": "b", "score": 1}]', "s.json")
    assert list(_scores(osel.import_scores(p, where={"v.w": True}))) == ["a"]


def test_where_errors(tmp_path: Path, capsys):
    text = "id,arm,score\n1,a,1\n2,b,0\n"
    err = _refused(tmp_path, capsys, text, "--where", "arm=A")
    assert "no rows left" in err and "'a', 'b'" in err
    assert "'arm'" in _refused(tmp_path, capsys, text, "--where", "mode=a")
    assert "COLUMN=VALUE" in _refused(tmp_path, capsys, text, "--where", "arm")
    assert "two values" in _refused(tmp_path, capsys, text, "--where", "arm=a", "--where", "arm=b")


# --- gzip --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "text", "fmt"),
    [
        ("s.csv.gz", "id,score\nq1,1\nq2,0.25\n", "CSV"),
        ("s.tsv.gz", "id\tscore\nq1\t1\nq2\t0.25\n", "TSV"),
        ("s.jsonl.gz", "\n".join(map(json.dumps, ROWS)), "JSON Lines"),
        ("s.json.gz", json.dumps(ROWS), "JSON"),
        ("s.csv", "id,score\nq1,1\nq2,0.25\n", "CSV"),  # compressed without saying so
    ],
)
def test_gzip(tmp_path: Path, name: str, text: str, fmt: str):
    rec = osel.import_scores(_file(tmp_path, gzip.compress(text.encode()), name))
    assert _scores(rec) == {"q1": 1.0, "q2": 0.25}
    assert (rec.name, rec.config["format"]) == ("s", fmt)


def test_damaged_gzip_exits_2(tmp_path: Path, capsys):
    good = gzip.compress(b"id,score\n" + b"".join(b"q%d,1\n" % i for i in range(500)))
    corrupt = bytearray(good)
    corrupt[len(good) // 2] ^= 0xFF
    for data in (good[:-20], good[:12], good[:2], bytes(corrupt), good[:-8] + b"\0" * 8, good + b"junk"):
        assert "damaged" in _refused(tmp_path, capsys, data, name="s.csv.gz")
        assert main(["compare", str(tmp_path / "s.csv.gz"), str(tmp_path / "s.csv.gz")]) == 2
        assert "damaged" in capsys.readouterr().err


def test_gzip_bomb_exits_2(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setattr(scores_module, "MAX_GZIP_BYTES", 1024 * 1024)
    bomb = gzip.compress(b"id,score\n" + b"\n" * (1024 * 1024))
    assert len(bomb) < 5_000
    assert "1 MiB when decompressed" in _refused(tmp_path, capsys, bomb, name="s.csv.gz")
    p = str(tmp_path / "s.csv.gz")
    assert main(["compare", p, p]) == 2
    assert "1 MiB" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "text", "limit"),
    [
        ("s.json.gz", "[" + ",".join(["{}"] * 60) + "]", "MAX_GZIP_OBJECTS"),
        ("s.jsonl.gz", "{}\n" * 60, "MAX_GZIP_LINES"),
        ("s.csv.gz", "id,score\n" + "a,1\n" * 60, "MAX_GZIP_LINES"),
    ],
)
def test_dense_gzip_is_refused_before_parsing(tmp_path, monkeypatch, capsys, name, text, limit):
    monkeypatch.setattr(scores_module, limit, 50)
    data = gzip.compress(text.encode())
    assert "more than 50" in _refused(tmp_path, capsys, data, name=name)
    p = str(tmp_path / name)
    assert main(["compare", p, p]) == 2
    assert "more than 50" in capsys.readouterr().err


def test_200_000_gzip_rows_fit_the_limits():
    row = '{"id": "q123456", "model": "m", "metrics": {"recall": 0.5}, "tags": ["a"], "answer": "' + "x" * 200
    assert 200_000 * (len(row) + 4) < scores_module.MAX_GZIP_BYTES
    assert 200_000 * (row.count("{") + row.count("[")) < scores_module.MAX_GZIP_OBJECTS
    assert scores_module.MAX_GZIP_LINES > 200_000


# --- after the import ------------------------------------------------------------------------------


def test_import_prints_the_next_command(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    _file(tmp_path, "id,score\nq1,1\nq2,0\n")

    def next_lines(*args: str) -> list[str]:
        assert main(["import", "scores", "s.csv", *args]) == 0
        new, old = capsys.readouterr().out.splitlines()[-2:]
        assert new.startswith("  if this is the new run:  ") and old.startswith("  if this is the old run:  ")
        return [new.split(":  ")[1], old.split(":  ")[1]]

    def next_line(*args: str) -> str:
        return next_lines(*args)[0]

    assert next_lines("-o", "new.json") == [
        "osel compare OLD.json new.json --paired-method auto",
        "osel compare new.json NEW.json --paired-method auto",
    ]
    shutil.copy("new.json", "OLD.json")
    assert main(["compare", "OLD.json", "new.json", "--paired-method", "auto"]) == 0
    capsys.readouterr()
    (tmp_path / "runs.txt").write_text(next_line(), encoding="utf-8")
    run_id = (tmp_path / "runs.txt").read_text(encoding="utf-8").split()[3]
    assert main(["run", "show", run_id]) == 0
    capsys.readouterr()
    assert "$" not in next_line("-o", "a$b.json")  # the run ID is printed instead
    assert main(["import", "scores", "s.csv", "--json"]) == 0
    json.loads(capsys.readouterr().out)


def test_warns_when_every_score_is_the_same(tmp_path: Path):
    same = osel.import_scores(_file(tmp_path, "id,score\na,1\nb,1\nc,\n"))
    assert any("every score is 1;" in w for w in same.warnings)
    for text in ("id,score\na,1\nb,0\n", "id,score\na,1\n"):
        assert not any("every score" in w for w in osel.import_scores(_file(tmp_path, text)).warnings)


@pytest.mark.parametrize(
    ("column", "warns"),
    [("latency_ms", True), ("latencyMs", True), ("total cost", True), ("m.Loss", True), ("tokens", True),
     ("error", True), ("time", True), ("score", False), ("closest", False), ("sometimes", False)],
)
def test_warns_when_a_name_suggests_lower_is_better(tmp_path: Path, column: str, warns: bool):
    p = _file(tmp_path, f"id,{column}\na,1\nb,2\n")
    rec = osel.import_scores(p, score_columns=column)
    assert any("lower is better" in w for w in rec.warnings) is warns
    assert rec.metrics[column]["higher_is_better"] is True  # a warning never changes the direction
    rec = osel.import_scores(p, score_columns=column, lower_is_better=column)
    assert not any("lower is better" in w for w in rec.warnings)


@pytest.mark.parametrize("column", ["latency_ms", "total cost", "-time"])
def test_the_lower_is_better_warning_names_an_option_that_works(tmp_path: Path, capsys, column: str):
    p = _file(tmp_path, f"id,{column}\na,1\nb,2\n")
    warning = next(w for w in osel.import_scores(p, score_columns=column).warnings if "lower is better" in w)
    option = shlex.split(warning.split("again and add ")[1])
    assert main(["import", "scores", str(p), f"--score={column}", *option]) == 0
    assert "its name suggests" not in capsys.readouterr().out


def test_the_lower_is_better_warning_does_not_print_an_unsafe_name(tmp_path: Path):
    column = "cost\u201d; echo PWNED; \u201c"
    p = _file(tmp_path, f"id,{column}\na,1\nb,2\n")
    warning = next(w for w in osel.import_scores(p, score_columns=column).warnings if "lower is better" in w)
    assert warning.endswith("add --lower-is-better with that column name")


# --- printed commands are safe to paste -------------------------------------------------------------

UNSAFE = [
    "x\u201d; echo PWNED; echo \u201c", "x\u201e", "x\u2018", "x\u2019", "x\u201a", "x\u201b", "x\u02ba",
    "x\uff02", 'x"', "x'", "x$(a)", "x`a`", "%x%", "x\n  osel import scores evil", "x\r", "x\x1b[2J",
    "x\u202e", "x\u2028", "x;a", "x&a", "x|a", "x>a", "x\\", "x!a", "\u2013x",
]


@pytest.mark.parametrize("key", UNSAFE)
def test_no_command_is_printed_with_an_unsafe_key_from_the_file(tmp_path, capsys, key):
    text = json.dumps({key: ROWS})
    p = str(_file(tmp_path, text, "s.json"))
    assert main(["compare", p, p]) == 2
    hint = capsys.readouterr().err
    refused = _refused(tmp_path, capsys, text, name="s.json")
    for err in (hint, refused):
        assert not _commands(err) and "no command is printed" in err
        assert "\x1b" not in err and "Rename" not in err


@pytest.mark.parametrize("key", ["rows", "my rows", "a-b_c/d.e", "-rows"])
def test_commands_with_a_safe_key_work_as_printed(tmp_path, monkeypatch, capsys, key):
    monkeypatch.chdir(tmp_path)
    _file(tmp_path, json.dumps({key: ROWS}), "s.json")
    assert main(["compare", "s.json", "s.json"]) == 2
    (hint,) = _commands(capsys.readouterr().err)
    assert main(["import", "scores", "s.json"]) == 2
    (suggestion,) = _commands(capsys.readouterr().err)
    for command in (hint, suggestion):
        assert main(command) == 0


@pytest.mark.parametrize("text", UNSAFE)
def test_unsafe_file_names_and_options_are_never_in_a_command(text):
    if text in ("x'", "x;a", "x&a", "x|a", "x>a"):  # plain characters inside the quotes _quote adds
        assert shlex.split(_detect.command(["osel", text]) or "") == ["osel", text]
    else:
        assert _detect.command(["osel", text]) is None


def test_letters_of_other_scripts_are_allowed_in_file_names():
    for name in ("r\u00e9sultats.csv", "\u7d50\u679c.csv", "\u0928\u0924\u0940\u091c\u0947.csv"):
        assert _detect.command([name]) is not None


@pytest.mark.parametrize("name", ["a\u201d; echo PWNED; echo \u201c.csv", "a\u2019b.csv", "a\u201eb.csv"])
def test_curly_quotes_in_a_file_name_get_advice(tmp_path, capsys, name):
    p = str(_file(tmp_path, "id,score\nq1,1\n", name))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert "Rename" in err and not _commands(err)
    q = _file(tmp_path, json.dumps({"rows": ROWS}), name.replace(".csv", ".json"))
    assert main(["import", "scores", str(q)]) == 2
    assert not _commands(capsys.readouterr().err)
    out = str(tmp_path / name.replace(".csv", ".out.json"))
    assert main(["--store", str(tmp_path / "s"), "import", "scores", p, "-o", out]) == 0
    assert "\u201d" not in capsys.readouterr().out.splitlines()[-1]


# --- threads ---------------------------------------------------------------------------------------


def test_only_one_thread_at_a_time_changes_the_field_limit(tmp_path: Path, monkeypatch):
    paths = [_file(tmp_path, f'id,note,score\na,"{"x" * 200_000}",1\n', f"{i}.csv") for i in range(2)]
    limit = csv.field_size_limit()
    first_in, second_in, release = threading.Event(), threading.Event(), threading.Event()
    real_reader = csv.reader

    def reader(*args, **kwargs):
        if first_in.is_set():
            second_in.set()
        else:
            first_in.set()
            assert release.wait(30)
        return real_reader(*args, **kwargs)

    monkeypatch.setattr(scores_module.csv, "reader", reader)
    results: list[object] = []

    def work(path: Path) -> None:
        try:
            results.append(_scores(osel.import_scores(path)))
        except Exception as exc:  # noqa: BLE001 - shown by the assertion below
            results.append(exc)

    threads = [threading.Thread(target=work, args=(p,)) for p in paths]
    threads[0].start()
    assert first_in.wait(30)
    threads[1].start()
    overlapped = second_in.wait(0.5)
    release.set()
    for t in threads:
        t.join(30)
    assert not overlapped
    assert results == [{"a": 1.0}, {"a": 1.0}]
    assert csv.field_size_limit() == limit


# --- hints when a raw file is given to compare or check -------------------------------------------

LIGHTEVAL = "lighteval/details_toy_mc_2026-12-21T10-00-00.000000.jsonl"
RAW = [
    ("promptfoo/results_baseline.json", "promptfoo"),
    ("lm_eval/samples_toy_baseline.jsonl", "lm-eval"),
    ("deepeval/test_run_baseline.json", "deepeval"),
    ("deepeval/latest_test_run_mixed.json", "deepeval"),
    (LIGHTEVAL, "lighteval"),
    ("lighteval/details_toy_mc_legacy_2026-12-21T10-00-00.000000.jsonl", "lighteval"),
]


@pytest.mark.parametrize("command", ["compare", "check"])
@pytest.mark.parametrize(("fixture", "source"), RAW)
def test_raw_tool_files_get_the_import_command(tmp_path, capsys, command, fixture, source):
    raw = str(FIX / fixture)
    args = [raw, raw] if command == "compare" else ["--baseline", raw, "--current", raw]
    assert main(["--store", str(tmp_path / "store"), command, *args]) == 2
    err = capsys.readouterr().err
    assert "not an osel run" in err and f"osel import {source} " in err
    assert "schema_version" not in err and "Extra data" not in err
    assert not (tmp_path / "store").exists()


def _commands(err: str) -> list[list[str]]:
    # POSIX rules on every platform: on Windows the command may be pasted into Git Bash.
    lines = [line[len("  osel import "):] for line in err.splitlines() if line.startswith("  osel import ")]
    return [["import", *shlex.split(line)] for line in lines]


@pytest.mark.parametrize("command", ["compare", "check"])
@pytest.mark.parametrize("name", ["old scores.csv", "old.tsv", "old.jsonl"])
def test_the_printed_scores_commands_work_as_printed(tmp_path, monkeypatch, capsys, command, name):
    monkeypatch.chdir(tmp_path)
    paths = []
    for folder in ("a", "b"):
        (tmp_path / folder).mkdir()
        text = {"csv": "id,score\nq1,1\n", "tsv": "id\tscore\nq1\t1\n", "jsonl": '{"id": "q1", "score": 1}\n'}
        paths.append(str(_file(tmp_path / folder, text[name.rsplit(".")[-1]], name)))
    args = paths if command == "compare" else ["--baseline", paths[0], "--current", paths[1]]
    assert main([command, *args]) == 2
    commands = _commands(capsys.readouterr().err)
    assert len(commands) == 2  # both files are reported at once
    outputs = [c[c.index("-o") + 1] for c in commands]
    assert len(set(outputs)) == 2  # same file name in two folders: neither run overwrites the other
    for c in commands:
        assert main(c) == 0
    args = outputs if command == "compare" else ["--baseline", outputs[0], "--current", outputs[1]]
    assert main([command, *args]) == 0


def test_scores_hint_names_the_columns_when_they_are_not_the_defaults(tmp_path, capsys):
    p = str(_file(tmp_path, "question,correct\nq1,1\n"))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert "--id COLUMN --score COLUMN" in err and "'question', 'correct'" in err


@pytest.mark.parametrize(
    ("name", "separator", "label"), [("s.csv", ";", "';'"), ("s.txt", ";", "';'"), ("s.csv", "\t", "a tab")]
)
def test_hint_names_a_wrong_separator(tmp_path, capsys, name, separator, label):
    p = str(_file(tmp_path, f"id{separator}score\nq1{separator}0,85\n", name))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert f"separated by {label}" in err and "osel import scores" in err
    assert "COLUMN" not in err and "id;score" not in err


@pytest.mark.parametrize(
    ("name", "text", "source"),
    [("s.csv", "id,score\nq1,1\n", "scores"), ("r.json", '{"results": {"results": []}}', "promptfoo")],
)
def test_hint_for_utf16_says_to_save_as_utf8(tmp_path, capsys, name, text, source):
    p = str(_file(tmp_path, text.encode("utf-16"), name))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert "UTF-16" in err and "save it as UTF-8" in err and f"osel import {source}" in err
    assert "COLUMN" not in err


@pytest.mark.parametrize("path", [r"C:\runs\old.csv", r"runs\new scores.csv", "runs/old.csv", "a&b;(c).csv"])
@pytest.mark.parametrize("windows", [True, False])
def test_quoted_paths_survive_a_posix_shell(path, windows):
    assert shlex.split(_detect._quote(path, windows=windows)) == [path]


def test_plain_paths_are_not_quoted():
    assert _detect._quote("runs/old.csv", windows=True) == "runs/old.csv"


@pytest.mark.parametrize("name", ["$(calc).csv", "a`b`.csv", "%PATH%.csv"])
def test_names_a_shell_could_expand_get_advice_not_a_command(tmp_path, capsys, name):
    p = str(_file(tmp_path, "id,score\nq1,1\n", name))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert "Rename" in err and "osel import scores" in err and " -o " not in err


def test_names_starting_with_a_dash_work_as_printed(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    _file(tmp_path, "id,score\nq1,1\n", "-old.csv")
    assert main(["compare", "--", "-old.csv", "-old.csv"]) == 2
    (command,) = _commands(capsys.readouterr().err)
    assert command[2] == "./-old.csv"
    assert main(command) == 0


def test_parquet_is_recognised_by_its_magic_bytes(tmp_path, capsys):
    p = str(_file(tmp_path, b"PAR1\xff\xfe\x00PAR1", "details.parquet"))
    assert main(["compare", p, p]) == 2
    assert "osel import lighteval" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("run.json", '{"schema_version": "9", "run_id": "x", "results": {"results": []}}'),
        ("run.json", '{"schema_version": "1", "run_id": "x"'),
        ("x.json", "{}"),
        ("x.json", "[1, 2]"),
        ("x.json", "[" * 100_000),
        ("x.json", ""),
        ("notes.txt", "hello, world\n"),
        ("data.jsonl", '{"id": "a", "input": "x"}\n{"id": "b", "input": "y"}\n'),
        ("bin.csv", b"\x80\x81\x00\x01"),
    ],
)
def test_unrecognised_files_print_no_command_and_keep_the_original_error(tmp_path, capsys, name, text):
    p = str(_file(tmp_path, text, name))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert err.startswith("error: ") and "osel import" not in err


def test_true_and_false_in_a_csv_are_shown_as_1_and_0(tmp_path, capsys):
    p = _file(tmp_path, "id,score\na,True\nb,False\nc,True\nd,True\n")
    assert main(["--store", str(tmp_path / "store"), "import", "scores", str(p)]) == 0
    out = capsys.readouterr().out
    assert "true/false or pass/fail read as 1/0" in out and "0.7500" in out


@pytest.mark.parametrize(
    ("data", "name", "options"),
    [
        ({"meta": {}, "rows": [{"id": "a", "score": 1}]}, "r.json", "--rows rows -o"),
        ({"out": {"rows": [{"id": "a", "score": 1}]}}, "r.json", "--rows out.rows -o"),
        ([{"id": "a", "score": 1}], "r.json", "r.json -o"),
        ({"rows": [{"qid": "a", "m": {"f1": 0.5}}]}, "r.json.gz", "--rows rows --id COLUMN --score COLUMN"),
        ({"a": [{"id": "a", "score": 1}], "b": [{"id": "a", "ok": True}]}, "r.json", "--rows KEY"),
        ([{"input": "x", "output": "y", "passed": True}], "r.json", "--id COLUMN --score COLUMN"),
    ],
)
def test_other_json_results_get_a_scores_command(tmp_path, capsys, data, name, options):
    text = json.dumps(data).encode()
    p = str(_file(tmp_path, gzip.compress(text) if name.endswith(".gz") else text, name))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert "not an osel run" in err and "osel import scores" in err and options in err.replace('"', "")
    assert "schema_version" not in err


@pytest.mark.parametrize("text", ["{}", '{"accuracy": 0.7}', "[1, 2]", '[{"id": "a", "input": "x"}]'])
def test_json_without_rows_points_to_the_docs(tmp_path, capsys, text):
    p = str(_file(tmp_path, text, "x.json"))
    assert main(["compare", p, p]) == 2
    err = capsys.readouterr().err
    assert "not an osel run" in err and "docs/compare-scores/" in err and "schema_version" not in err


def test_a_compressed_file_of_another_tool_says_to_decompress(tmp_path, capsys):
    raw = (FIX / "promptfoo/results_baseline.json").read_bytes()
    p = str(_file(tmp_path, gzip.compress(raw), "r.json.gz"))
    assert main(["compare", p, p]) == 2
    assert "decompress" in capsys.readouterr().err


def test_a_good_run_is_not_inspected(tmp_path, monkeypatch, capsys):
    def fail(*_: object) -> None:
        raise AssertionError("a valid run must not be sniffed")

    monkeypatch.setattr(_detect, "import_hint", fail)
    path = str(osel.save_run(_run(tmp_path, {"a": 1, "b": 0}), tmp_path / "r.json"))
    assert main(["compare", path, path]) == 0
