"""Importing lm-evaluation-harness per-sample logs (``--log_samples``) as osel runs (#80).

The fixtures in ``tests/fixtures/lm_eval/`` are small hand-written files with exactly the keys
lm-eval v0.4 writes per sample (``doc_id``, ``doc``, ``target``, ``arguments``, ``resps``,
``filtered_resps``, ``filter``, ``metrics``, ``doc_hash``, ``prompt_hash``, ``target_hash``, plus
one top-level key per metric). See ``lm_eval/evaluator.py`` in EleutherAI/lm-evaluation-harness.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import osel
from osel.cli import main
from osel.errors import InvalidInputError

FIX = Path(__file__).parent / "fixtures" / "lm_eval"
BASE = FIX / "samples_toy_baseline.jsonl"
CUR = FIX / "samples_toy_current.jsonl"
TWO = FIX / "samples_toy_two_filters.jsonl"
BLEU = FIX / "samples_toy_bleu.jsonl"


def test_import_builds_a_run_from_per_sample_scores():
    rec = osel.import_lm_eval(BASE, metrics=["acc"])
    assert [e["id"] for e in rec.examples] == ["0", "1", "2"]
    assert [e["scores"]["acc"] for e in rec.examples] == [1.0, 0.0, 1.0]
    assert rec.aggregates["acc"]["n"] == 3
    assert rec.aggregates["acc"]["mean"] == pytest.approx(2 / 3)
    assert rec.metrics["acc"]["higher_is_better"] is True
    assert rec.name == "samples_toy_baseline"
    assert rec.config["importer"] == "lm-eval"


def test_two_runs_on_the_same_docs_share_identity_and_compare():
    base = osel.import_lm_eval(BASE, metrics=["acc"])
    cur = osel.import_lm_eval(CUR, metrics=["acc"])
    assert base.dataset["identity"] == cur.dataset["identity"]
    comp = osel.compare_runs(base, cur)
    assert comp.metrics[0].delta == pytest.approx(1 / 3)


def test_identity_ignores_the_prompt_but_not_the_documents(tmp_path: Path):
    rows = [json.loads(line) for line in BASE.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        r["prompt_hash"] = "different-prompt"
    p = tmp_path / "samples_prompt.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    same = osel.import_lm_eval(p, metrics=["acc"]).dataset["identity"]
    rows[0]["doc_hash"] = "another-document"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    other = osel.import_lm_eval(p, metrics=["acc"]).dataset["identity"]
    base = osel.import_lm_eval(BASE, metrics=["acc"]).dataset["identity"]
    assert same == base and other != base


def test_single_metric_is_the_default_and_several_need_a_choice():
    with pytest.raises(InvalidInputError, match="acc, acc_norm"):
        osel.import_lm_eval(BASE)
    rec = osel.import_lm_eval(BASE, metrics=["acc", "acc_norm"])
    assert set(rec.aggregates) == {"acc", "acc_norm"}


def test_several_filters_need_a_choice():
    with pytest.raises(InvalidInputError, match="flexible-extract, strict-match"):
        osel.import_lm_eval(TWO, metrics=["exact_match"])
    rec = osel.import_lm_eval(TWO, metrics=["exact_match"], filter="strict-match")
    assert [e["scores"]["exact_match"] for e in rec.examples] == [0.0, 0.0, 1.0]
    assert rec.config["filter"] == "strict-match"


def test_unknown_metric_and_filter_are_invalid_input():
    with pytest.raises(InvalidInputError, match="not in this file"):
        osel.import_lm_eval(BASE, metrics=["f1"])
    with pytest.raises(InvalidInputError, match="no samples with filter"):
        osel.import_lm_eval(BASE, metrics=["acc"], filter="strict-match")


def test_non_scalar_metric_values_are_rejected_not_dropped():
    with pytest.raises(InvalidInputError, match="'bleu'.*corpus-level"):
        osel.import_lm_eval(BLEU, metrics=["bleu"])


def test_duplicate_doc_ids_and_bad_lines_are_invalid(tmp_path: Path):
    line = BASE.read_text(encoding="utf-8").splitlines()[0]
    dup = tmp_path / "dup.jsonl"
    dup.write_text(line + "\n" + line + "\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="doc_id 0 appears 2 times"):
        osel.import_lm_eval(dup, metrics=["acc"])
    bad = tmp_path / "bad.jsonl"
    bad.write_text(line + "\n{not json\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="line 2"):
        osel.import_lm_eval(bad, metrics=["acc"])
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="no samples"):
        osel.import_lm_eval(empty)


def test_missing_doc_hash_falls_back_to_hashing_the_doc(tmp_path: Path):
    rows = [json.loads(line) for line in BASE.read_text(encoding="utf-8").splitlines()]
    for r in rows:
        del r["doc_hash"], r["target_hash"]
    p = tmp_path / "old.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    a = osel.import_lm_eval(p, metrics=["acc"])
    b = osel.import_lm_eval(p, metrics=["acc"])
    assert a.dataset["identity"] == b.dataset["identity"]
    assert a.aggregates["acc"]["n"] == 3


def test_lower_is_better_is_recorded():
    rec = osel.import_lm_eval(BASE, metrics=["acc"], lower_is_better=["acc"])
    assert rec.metrics["acc"]["higher_is_better"] is False
    with pytest.raises(InvalidInputError, match="lower-is-better"):
        osel.import_lm_eval(BASE, metrics=["acc"], lower_is_better=["acc_norm"])


def test_cli_import_then_compare(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    store = tmp_path / "runs"
    for src, out in ((BASE, "base.json"), (CUR, "cur.json")):
        code = main(["--store", str(store), "import", "lm-eval", str(src), "--metric", "acc",
                     "-o", out])
        assert code == 0
    out = capsys.readouterr().out
    assert "Saved run" in out and "base.json" in out
    assert len(list(store.glob("*.json"))) == 2
    assert main(["compare", "base.json", "cur.json"]) == 0
    assert "acc" in capsys.readouterr().out


def test_cli_invalid_input_exits_2(capsys):
    assert main(["import", "lm-eval", str(TWO), "--metric", "exact_match"]) == 2
    assert "--filter" in capsys.readouterr().err


def test_imported_run_matches_published_schema():
    jsonschema = pytest.importorskip("jsonschema")
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas" / "run-record-v1.schema.json").read_text(encoding="utf-8"))
    rec = osel.import_lm_eval(TWO, metrics=["exact_match"], filter="flexible-extract")
    jsonschema.Draft202012Validator(schema).validate(json.loads(json.dumps(rec.to_dict())))


def _rows() -> list[dict]:
    return [json.loads(line) for line in BASE.read_text(encoding="utf-8").splitlines()]


def _write(tmp_path: Path, rows: list[dict], text: str | None = None) -> Path:
    p = tmp_path / "samples_case.jsonl"
    p.write_text(text if text is not None else "\n".join(json.dumps(r) for r in rows),
                 encoding="utf-8")
    return p


def test_huge_integer_score_is_invalid_input_not_a_crash(tmp_path: Path):
    line = BASE.read_text(encoding="utf-8").splitlines()[0].replace('"acc": 1.0', '"acc": 1' + "0" * 400)
    with pytest.raises(InvalidInputError, match="not a finite number"):
        osel.import_lm_eval(_write(tmp_path, [], line), metrics=["acc"])


@pytest.mark.parametrize("value", [float("nan"), None])
def test_nan_and_missing_scores_say_so(tmp_path: Path, value):
    rows = _rows()
    rows[0]["acc"] = value
    p = _write(tmp_path, [], "\n".join(json.dumps(r) for r in rows).replace("NaN", "NaN"))
    with pytest.raises(InvalidInputError, match="not a finite number") as info:
        osel.import_lm_eval(p, metrics=["acc"])
    assert "corpus-level" not in str(info.value)


def test_fallback_hash_matches_lm_eval_formula(tmp_path: Path):
    with_hashes = osel.import_lm_eval(BASE, metrics=["acc"]).dataset["identity"]
    rows = _rows()
    for r in rows:
        del r["doc_hash"], r["target_hash"]
    without = osel.import_lm_eval(_write(tmp_path, rows), metrics=["acc"]).dataset["identity"]
    assert with_hashes == without


def test_null_filter_is_treated_like_a_missing_filter(tmp_path: Path):
    rows = _rows()
    for r in rows:
        r["filter"] = None
    rec = osel.import_lm_eval(_write(tmp_path, rows), metrics=["acc"])
    assert rec.config["filter"] == "none"


def test_plain_string_metric_arguments_are_accepted(tmp_path: Path):
    rec = osel.import_lm_eval(BASE, metrics="acc", lower_is_better="acc")  # type: ignore[arg-type]
    assert set(rec.aggregates) == {"acc"} and rec.metrics["acc"]["higher_is_better"] is False
    rows = _rows()
    for r in rows:
        r["metrics"] = "acc"
    assert set(osel.import_lm_eval(_write(tmp_path, rows)).aggregates) == {"acc"}


@pytest.mark.parametrize("bad", [None, {"a": 1}, 1.5, True])
def test_invalid_doc_id_is_rejected(tmp_path: Path, bad):
    rows = _rows()
    rows[1]["doc_id"] = bad
    with pytest.raises(InvalidInputError, match="doc_id"):
        osel.import_lm_eval(_write(tmp_path, rows), metrics=["acc"])
