"""Importing Hugging Face lighteval per-sample details files as osel runs.

The fixtures in ``tests/fixtures/lighteval/`` are small hand-written JSON Lines files with exactly the
columns lighteval writes to ``details_<task>_<timestamp>.parquet``: ``doc``, ``model_response`` and
``metric`` for lighteval >= 0.11, and the flat ``example``/``choices``/``gold``/``gold_index``/
``metrics``/... columns for lighteval 0.8-0.10, and the same flat columns with every cell written as
``str(value)`` for lighteval 0.4-0.7 (see ``DetailsLogger.Detail`` in
``src/lighteval/logging/info_loggers.py``). The Parquet tests write the same rows with pyarrow.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any

import pytest

import osel
from osel.cli import main
from osel.errors import InvalidInputError
from osel.importers import lighteval as lv

FIX = Path(__file__).parent / "fixtures" / "lighteval"
BASE = FIX / "details_toy_mc_2026-12-21T10-00-00.000000.jsonl"
CUR = FIX / "details_toy_mc_2026-12-21T11-00-00.000000.jsonl"
GEN = FIX / "details_toy_gen_2026-12-21T10-00-00.000000.jsonl"
LEGACY = FIX / "details_toy_mc_legacy_2026-12-21T10-00-00.000000.jsonl"
STRCELLS = FIX / "details_toy_mc_strcells_2024-05-23T12-43-02.109891.jsonl"


def _rows(path: Path = BASE) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _write(tmp_path: Path, rows: list[dict[str, Any]], name: str = "details_case_2026.jsonl") -> Path:
    p = tmp_path / name
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return p


def _parquet(tmp_path: Path, rows: list[dict[str, Any]], name: str = "details_toy_mc_2026.parquet") -> Path:
    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    p = tmp_path / name
    pq.write_table(pa.Table.from_pylist(rows), p)
    return p


def test_import_builds_a_run_keyed_by_doc_id():
    rec = osel.import_lighteval(BASE, metrics=["acc"])
    assert sorted(e["id"] for e in rec.examples) == ["0", "4", "7"]
    scores = {e["id"]: e["scores"]["acc"] for e in rec.examples}
    assert scores == {"4": 1.0, "0": 0.0, "7": 1.0}
    assert rec.aggregates["acc"]["mean"] == pytest.approx(2 / 3)
    assert rec.metrics["acc"]["higher_is_better"] is True
    assert rec.config["importer"] == "lighteval"
    assert rec.config["layout"] == "lighteval>=0.11"
    assert rec.config["task"] == "toy_mc|0"
    assert rec.name == BASE.stem
    assert not any("samples per document" in w for w in rec.warnings)


def test_two_runs_pair_by_doc_id_whatever_the_row_order():
    base = osel.import_lighteval(BASE, metrics=["acc"])
    cur = osel.import_lighteval(CUR, metrics=["acc"])
    assert [e["id"] for e in cur.examples] != [e["id"] for e in base.examples]  # shuffled
    assert base.dataset["identity"] == cur.dataset["identity"]
    comp = osel.compare_runs(base, cur, paired_method="auto")
    assert comp.metrics[0].delta == pytest.approx(1 / 3)
    assert (comp.metrics[0].discordant_b, comp.metrics[0].discordant_c) == (0, 1)


def test_identity_ignores_model_output_but_not_document_content(tmp_path: Path):
    rows = _rows()
    for r in rows:
        r["model_response"]["text"] = ["something else"]
        r["doc"]["fewshot_samples"] = [{"query": "another few-shot"}]
    same = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"]).dataset["identity"]
    rows[0]["doc"]["query"] = "Question: a different question?\nAnswer:"
    other = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"]).dataset["identity"]
    base = osel.import_lighteval(BASE, metrics=["acc"]).dataset["identity"]
    assert same == base and other != base


def test_doc_ids_pointing_at_other_documents_do_not_compare(tmp_path: Path):
    rows = _rows()
    rows[0]["doc"]["id"], rows[1]["doc"]["id"] = rows[1]["doc"]["id"], rows[0]["doc"]["id"]
    swapped = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])
    base = osel.import_lighteval(BASE, metrics=["acc"])
    assert swapped.dataset["identity"] != base.dataset["identity"]


def test_legacy_layout_is_keyed_by_content():
    rec = osel.import_lighteval(LEGACY, metrics=["acc"])
    assert rec.config["layout"] == "lighteval 0.8-0.10"
    assert rec.config["task"] == "toy_mc_legacy"
    ids = [e["id"] for e in rec.examples]
    assert len(set(ids)) == 3 and all(len(i) == 16 for i in ids)
    assert rec.aggregates["acc"]["mean"] == pytest.approx(2 / 3)


def test_legacy_runs_pair_by_content_whatever_the_row_order(tmp_path: Path):
    rows = _rows(LEGACY)
    rows.reverse()
    for r in rows:
        r["metrics"] = {"acc": 1, "acc_norm": 1}
        r["full_prompt"] = "different few-shot context\n" + r["example"]
    cur = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])
    base = osel.import_lighteval(LEGACY, metrics=["acc"])
    assert cur.dataset["identity"] == base.dataset["identity"]
    assert osel.compare_runs(base, cur).metrics[0].delta == pytest.approx(1 / 3)


def test_legacy_same_question_with_different_choices_is_two_examples(tmp_path: Path):
    rows = _rows(LEGACY)
    rows[1]["example"] = rows[0]["example"]  # ARC-Challenge has such pairs
    rec = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])
    assert len({e["id"] for e in rec.examples}) == 3


def test_single_metric_is_the_default_and_several_need_a_choice():
    with pytest.raises(InvalidInputError, match="acc, acc_norm; choose with --metric"):
        osel.import_lighteval(BASE)
    rec = osel.import_lighteval(BASE, metrics=["acc", "acc_norm"])
    assert set(rec.aggregates) == {"acc", "acc_norm"}
    assert set(osel.import_lighteval(GEN).aggregates) == {"pass@1:4_samples"}


def test_unknown_metric_and_stray_lower_is_better():
    with pytest.raises(InvalidInputError, match="not in this file; available: acc, acc_norm"):
        osel.import_lighteval(BASE, metrics=["f1"])
    with pytest.raises(InvalidInputError, match="lower-is-better"):
        osel.import_lighteval(BASE, metrics=["acc"], lower_is_better=["acc_norm"])
    rec = osel.import_lighteval(BASE, metrics=["acc"], lower_is_better="acc")  # type: ignore[arg-type]
    assert rec.metrics["acc"]["higher_is_better"] is False


def test_several_samples_per_document_warn():
    rec = osel.import_lighteval(GEN)
    assert rec.config["num_samples"] == 4
    assert sum("4 samples per document" in w for w in rec.warnings) == 1


def test_duplicate_doc_ids_are_refused(tmp_path: Path):
    rows = _rows()
    with pytest.raises(InvalidInputError, match="doc.id 4 appears 2 times"):
        osel.import_lighteval(_write(tmp_path, rows + rows[:1]), metrics=["acc"])


def test_duplicate_legacy_documents_are_refused(tmp_path: Path):
    rows = _rows(LEGACY)
    with pytest.raises(InvalidInputError, match="appears 2 times"):
        osel.import_lighteval(_write(tmp_path, rows + rows[:1]), metrics=["acc"])


def test_mixed_tasks_are_refused(tmp_path: Path):
    rows = _rows()
    rows[2]["doc"]["task_name"] = "other|0"
    with pytest.raises(InvalidInputError, match="several tasks"):
        osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])


@pytest.mark.parametrize("bad", [None, "", True, 1.5, {"a": 1}])
def test_invalid_doc_id_is_refused(tmp_path: Path, bad):
    rows = _rows()
    rows[1]["doc"]["id"] = bad
    with pytest.raises(InvalidInputError, match="doc.id"):
        osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])


def test_corpus_level_and_missing_values_are_rejected_not_dropped(tmp_path: Path):
    rows = _rows()
    rows[0]["metric"]["acc"] = ["prediction", "reference"]  # e.g. bleu keeps pairs per sample
    with pytest.raises(InvalidInputError, match="corpus-level"):
        osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])
    rows = _rows()
    rows[0]["metric"]["acc"] = None
    with pytest.raises(InvalidInputError, match="not a finite number"):
        osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])


def test_not_a_details_file(tmp_path: Path):
    with pytest.raises(InvalidInputError, match="not a lighteval details file"):
        osel.import_lighteval(_write(tmp_path, [{"doc_id": 0, "acc": 1}]))
    rows = _rows()
    mixed = rows[:2] + _rows(LEGACY)[:1]
    with pytest.raises(InvalidInputError, match="different layout"):
        osel.import_lighteval(_write(tmp_path, mixed), metrics=["acc"])
    bad = tmp_path / "bad.jsonl"
    bad.write_text(json.dumps(rows[0]) + "\n{not json\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="line 2"):
        osel.import_lighteval(bad)
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="no samples"):
        osel.import_lighteval(empty)
    with pytest.raises(InvalidInputError, match="file not found"):
        osel.import_lighteval(tmp_path / "missing.parquet")


def test_json_array_export_is_accepted(tmp_path: Path):
    p = tmp_path / "details.json"
    p.write_text(json.dumps(_rows()), encoding="utf-8")
    a = osel.import_lighteval(p, metrics=["acc"])
    assert a.dataset["identity"] == osel.import_lighteval(BASE, metrics=["acc"]).dataset["identity"]


def test_parquet_gives_the_same_run_as_json_lines(tmp_path: Path):
    p = _parquet(tmp_path, _rows())
    from_parquet = osel.import_lighteval(p, metrics=["acc", "acc_norm"])
    from_json = osel.import_lighteval(BASE, metrics=["acc", "acc_norm"])
    assert from_parquet.dataset["identity"] == from_json.dataset["identity"]
    assert from_parquet.aggregates == from_json.aggregates
    legacy = osel.import_lighteval(_parquet(tmp_path, _rows(LEGACY), "legacy.parquet"), metrics=["acc"])
    assert legacy.dataset["identity"] == osel.import_lighteval(LEGACY, metrics=["acc"]).dataset["identity"]


def test_parquet_struct_column_fills_missing_metrics_with_null(tmp_path: Path):
    rows = _rows()
    del rows[0]["metric"]["acc_norm"]  # pyarrow unifies the struct: acc_norm becomes null
    p = _parquet(tmp_path, rows)
    assert osel.import_lighteval(p, metrics=["acc"]).aggregates["acc"]["n"] == 3
    with pytest.raises(InvalidInputError, match="'acc_norm' for example 4 is None"):
        osel.import_lighteval(p, metrics=["acc_norm"])


def test_parquet_without_pyarrow_says_how_to_install(tmp_path: Path, monkeypatch):
    p = tmp_path / "details_x_2026.parquet"
    p.write_bytes(b"PAR1" + b"\0" * 16 + b"PAR1")
    real = importlib.import_module

    def fake(name: str, *args: Any) -> Any:
        if name.startswith("pyarrow"):
            raise ImportError("No module named 'pyarrow'")
        return real(name, *args)

    monkeypatch.setattr(lv.importlib, "import_module", fake)
    with pytest.raises(InvalidInputError, match=r"pip install 'osel\[lighteval\]'"):
        osel.import_lighteval(p)


def test_corrupt_parquet_is_invalid_input(tmp_path: Path):
    pytest.importorskip("pyarrow")
    p = tmp_path / "details_x_2026.parquet"
    p.write_bytes(b"PAR1" + b"garbage" * 4 + b"PAR1")
    with pytest.raises(InvalidInputError, match="cannot read"):
        osel.import_lighteval(p)


def test_cli_import_then_compare(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    store = tmp_path / "runs"
    for src, out in ((BASE, "base.json"), (CUR, "cur.json")):
        code = main(["--store", str(store), "import", "lighteval", str(src), "--metric", "acc",
                     "-o", out])
        assert code == 0
    out = capsys.readouterr().out
    assert "Saved run" in out and "base.json" in out
    assert len(list(store.glob("*.json"))) == 2
    assert main(["compare", "base.json", "cur.json", "--paired-method", "auto"]) == 0
    assert "McNemar" in capsys.readouterr().out


def test_cli_invalid_input_exits_2(capsys):
    assert main(["import", "lighteval", str(BASE)]) == 2
    assert "--metric" in capsys.readouterr().err


def test_cli_json_summary_and_warning(tmp_path: Path, capsys):
    assert main(["--store", str(tmp_path / "runs"), "import", "lighteval", str(GEN), "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert any("samples per document" in w for w in summary["warnings"])


def test_imported_run_matches_published_schema():
    jsonschema = pytest.importorskip("jsonschema")
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas" / "run-record-v1.schema.json").read_text(encoding="utf-8"))
    for rec in (osel.import_lighteval(GEN), osel.import_lighteval(LEGACY, metrics=["acc"])):
        jsonschema.Draft202012Validator(schema).validate(json.loads(json.dumps(rec.to_dict())))


def test_string_cell_layout_parses_and_matches_the_typed_layout():
    rec = osel.import_lighteval(STRCELLS, metrics=["acc", "acc_norm"])
    assert rec.config["layout"] == "lighteval 0.3-0.7 (string cells)"
    typed = osel.import_lighteval(LEGACY, metrics=["acc", "acc_norm"])
    assert rec.dataset["identity"] == typed.dataset["identity"]
    assert rec.aggregates == typed.aggregates
    assert _rows(STRCELLS)[0]["metrics"] == "{'acc': 1, 'acc_norm': 1}"


def test_string_cell_layout_pairs_with_another_string_cell_run(tmp_path: Path):
    rows = _rows(STRCELLS)
    rows.reverse()
    for r in rows:
        r["metrics"] = "{'acc': 1, 'acc_norm': 1}"
    cur = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])
    base = osel.import_lighteval(STRCELLS, metrics=["acc"])
    assert osel.compare_runs(base, cur).metrics[0].delta == pytest.approx(1 / 3)


def test_string_cell_layout_from_parquet(tmp_path: Path):
    rec = osel.import_lighteval(_parquet(tmp_path, _rows(STRCELLS)), metrics=["acc"])
    assert rec.dataset["identity"] == osel.import_lighteval(STRCELLS, metrics=["acc"]).dataset["identity"]


@pytest.mark.parametrize(
    ("cell", "message"),
    [
        ("__import__('os').getcwd()", "not a Python literal"),
        ("{'acc': nan}", "not a Python literal"),
        ("{1, 2}", "holds a set"),
        ("[{1, 2, 3}]", "holds a set"),
        ("{'acc': [1, {2: 3}]}", "non-string key 2"),
        ("{'acc': 1e999}", "non-finite"),
        ("b'acc'", "holds a bytes"),
        ("[1, 2]", "no per-sample metric mapping"),
    ],
)
def test_bad_string_cells_are_invalid_input_never_evaluated(tmp_path: Path, cell, message):
    rows = _rows(STRCELLS)
    rows[1]["metrics"] = cell
    p = _write(tmp_path, rows)
    with pytest.raises(InvalidInputError, match=message):
        osel.import_lighteval(p, metrics=["acc"])
    assert main(["import", "lighteval", str(p), "--metric", "acc"]) == 2


def test_string_cell_non_numeric_metric_is_rejected(tmp_path: Path):
    rows = _rows(STRCELLS)
    rows[0]["metrics"] = "{'acc': ('pred', 'ref')}"  # tuples are not accepted inside either
    with pytest.raises(InvalidInputError, match="corpus-level"):
        osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])


def test_doc_ids_repeating_across_splits_fall_back_to_content_keys(tmp_path: Path):
    rows = _rows()
    extra = json.loads(json.dumps(rows[0]))
    extra["doc"]["query"] = "Question: 10-1?\nAnswer:"  # another split, same index
    rows.append(extra)
    rec = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])
    assert rec.aggregates["acc"]["n"] == 4
    assert all(len(e["id"]) == 16 for e in rec.examples)
    assert any("doc.id repeats" in w for w in rec.warnings)
    again = osel.import_lighteval(_write(tmp_path, list(reversed(rows)), "other.jsonl"), metrics=["acc"])
    assert again.dataset["identity"] == rec.dataset["identity"]


def test_oversized_string_cell_fails_fast_before_parsing(tmp_path: Path, monkeypatch):
    import time

    rows = _rows(STRCELLS)
    rows[2]["gold_index"] = "[" + "0," * (lv.MAX_CELL_CHARS // 2) + "0]"
    p = _write(tmp_path, rows)
    parsed: list[str] = []
    real = lv.ast.literal_eval
    monkeypatch.setattr(lv.ast, "literal_eval", lambda text: parsed.append(text) or real(text))
    start = time.perf_counter()
    message = r"row 3 column 'gold_index' is a 100,00\d-character string.*limit of 100,000"
    with pytest.raises(InvalidInputError, match=message):
        osel.import_lighteval(p, metrics=["acc"])
    assert time.perf_counter() - start < 2
    assert all(len(text) <= lv.MAX_CELL_CHARS for text in parsed)
    assert main(["import", "lighteval", str(p), "--metric", "acc"]) == 2


def test_nested_tuples_become_lists(tmp_path: Path):
    rows = _rows(STRCELLS)
    for r in rows:
        r["choices"] = r["choices"].replace("[", "(").replace("]", ")")
    rec = osel.import_lighteval(_write(tmp_path, rows), metrics=["acc"])
    assert rec.dataset["identity"] == osel.import_lighteval(STRCELLS, metrics=["acc"]).dataset["identity"]


@pytest.mark.parametrize("sep", ["\u2028", "\u2029", "\u0085"])
def test_raw_unicode_line_separators_do_not_split_records(tmp_path: Path, sep: str):
    rows = _rows()
    rows[0]["note"] = f"a{sep}b"
    path = tmp_path / "details_case_2026.jsonl"
    path.write_bytes("\n".join(json.dumps(r, ensure_ascii=False) for r in rows).encode("utf-8"))
    assert sep in path.read_text(encoding="utf-8")
    assert len(lv._read_json(path, path.read_text(encoding="utf-8"))) == len(rows)


@pytest.mark.parametrize("bad", ["9" * 5000, "[" * 200_000])
def test_hostile_json_is_invalid_input(tmp_path: Path, bad: str):
    path = tmp_path / "details_case_2026.jsonl"
    path.write_text('{"doc": ' + bad + "}\n", encoding="utf-8")
    with pytest.raises(InvalidInputError):
        lv._read_json(path, path.read_text(encoding="utf-8"))
