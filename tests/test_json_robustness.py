"""Robust JSON / JSON Lines reading: Unicode line separators, huge integers, deep nesting,
lone surrogates. Every case is checked through the API and through the CLI (exit code 2)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import osel
from osel.cli import main
from osel.dataset import load_dataset
from osel.errors import InvalidInputError
from osel.importers.lm_eval import _doc_hash
from osel.importers.promptfoo import vars_hash
from osel.record import load_run
from osel.runner import load_predictions

FIX = Path(__file__).parent / "fixtures"
SEPARATORS = ["\u2028", "\u2029", "\u0085"]
HUGE_INT = "1" * 5000
DEEP = "[" * 100_000 + "]" * 100_000


def _lm_lines() -> list[str]:
    text = (FIX / "lm_eval" / "samples_toy_baseline.jsonl").read_text(encoding="utf-8")
    return [ln for ln in text.split("\n") if ln.strip()]


def _with_doc_text(line: str, text: str) -> str:
    obj = json.loads(line)
    obj["doc"]["question"] = text
    obj.pop("doc_hash", None)
    return json.dumps(obj, ensure_ascii=False)


# --- 1. line separators inside JSON strings --------------------------------------------------


@pytest.mark.parametrize("sep", SEPARATORS)
def test_lm_eval_accepts_unicode_separators_inside_strings(tmp_path, sep):
    lines = _lm_lines()
    lines[1] = _with_doc_text(lines[1], f"Is 9{sep}prime?")
    assert sep in lines[1]
    src = tmp_path / "s.jsonl"
    src.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8", newline="")
    rec = osel.import_lm_eval(src, metrics=["acc"])
    assert [e["id"] for e in rec.examples] == ["0", "1", "2"]
    assert main(["--store", str(tmp_path / "runs"), "import", "lm-eval", str(src),
                 "--metric", "acc"]) == 0


def test_lm_eval_line_numbers_stay_right(tmp_path):
    lines = _lm_lines()
    lines[0] = _with_doc_text(lines[0], "a\u2028b\u2029c\u0085d")
    src = tmp_path / "s.jsonl"
    src.write_text("\n".join([lines[0], "", lines[1], "{broken"]) + "\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="line 4 is not valid JSON"):
        osel.import_lm_eval(src, metrics=["acc"])


@pytest.mark.parametrize("sep", SEPARATORS)
def test_dataset_jsonl_accepts_unicode_separators(tmp_path, sep):
    src = tmp_path / "d.jsonl"
    rows = [{"id": "a", "input": f"x{sep}y", "reference": "1"}, {"id": "b", "input": "z"}]
    src.write_text("\r\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8",
                   newline="")
    ds = load_dataset(src)
    assert [e.input for e in ds.examples] == [f"x{sep}y", "z"]
    assert main(["dataset", "validate", str(src)]) == 0


def test_dataset_jsonl_reports_correct_line(tmp_path):
    src = tmp_path / "d.jsonl"
    src.write_text('{"id": "a", "input": "x\u2028y"}\n{nope\n', encoding="utf-8")
    with pytest.raises(InvalidInputError) as info:
        load_dataset(src)
    assert "2" in str(info.value.details) or "line 2" in str(info.value)


@pytest.mark.parametrize("sep", SEPARATORS)
def test_predictions_accept_unicode_separators(tmp_path, sep):
    src = tmp_path / "p.jsonl"
    src.write_text(json.dumps({"id": "a", "output": f"1{sep}2"}, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    assert load_predictions(src) == {"a": f"1{sep}2"}


# --- 2. huge integers and deep nesting -------------------------------------------------------


@pytest.mark.parametrize("payload", [HUGE_INT, DEEP], ids=["huge-int", "deep"])
def test_lm_eval_refuses_unreadable_json(tmp_path, payload):
    src = tmp_path / "s.jsonl"
    src.write_text('{"doc_id": 0, "x": ' + payload + "}\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="line 1 is not valid JSON"):
        osel.import_lm_eval(src, metrics=["acc"])
    assert main(["--store", str(tmp_path / "r"), "import", "lm-eval", str(src)]) == 2


@pytest.mark.parametrize("payload", [HUGE_INT, DEEP], ids=["huge-int", "deep"])
def test_promptfoo_refuses_unreadable_json(tmp_path, payload):
    src = tmp_path / "r.json"
    src.write_text('{"results": ' + payload + "}", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="not valid JSON"):
        osel.import_promptfoo(src)
    assert main(["--store", str(tmp_path / "r"), "import", "promptfoo", str(src)]) == 2


@pytest.mark.parametrize("suffix", [".jsonl", ".json"])
@pytest.mark.parametrize("payload", [HUGE_INT, DEEP], ids=["huge-int", "deep"])
def test_dataset_refuses_unreadable_json(tmp_path, payload, suffix):
    src = tmp_path / ("d" + suffix)
    src.write_text(payload, encoding="utf-8")
    with pytest.raises(InvalidInputError):
        load_dataset(src)
    assert main(["dataset", "validate", str(src)]) == 2


@pytest.mark.parametrize("payload", [HUGE_INT, DEEP], ids=["huge-int", "deep"])
def test_predictions_and_run_files_refuse_unreadable_json(tmp_path, payload):
    src = tmp_path / "p.jsonl"
    src.write_text('{"id": "a", "output": ' + payload + "}\n", encoding="utf-8")
    with pytest.raises(InvalidInputError):
        load_predictions(src)
    run = tmp_path / "run.json"
    run.write_text(payload, encoding="utf-8")
    with pytest.raises(InvalidInputError):
        load_run(run)
    assert main(["run", "show", str(run)]) == 2


# --- 3. lone surrogates are refused, valid hashes unchanged ----------------------------------


def test_lm_eval_refuses_lone_surrogate(tmp_path):
    lines = _lm_lines()
    lines[0] = lines[0].replace('"Is 7 prime?"', '"Is 7 \\ud800 prime?"', 1)
    obj = json.loads(lines[0])
    obj.pop("doc_hash")
    lines[0] = json.dumps(obj)
    src = tmp_path / "s.jsonl"
    src.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(InvalidInputError, match="unpaired surrogate"):
        osel.import_lm_eval(src, metrics=["acc"])
    assert main(["--store", str(tmp_path / "r"), "import", "lm-eval", str(src),
                 "--metric", "acc"]) == 2


def test_promptfoo_refuses_lone_surrogate(tmp_path):
    data = json.loads((FIX / "promptfoo" / "results_baseline.json").read_text(encoding="utf-8"))
    data["results"]["results"][0]["vars"] = {"q": "\ud800"}
    src = tmp_path / "r.json"
    src.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(InvalidInputError, match="unpaired surrogate"):
        osel.import_promptfoo(src)
    assert main(["--store", str(tmp_path / "r"), "import", "promptfoo", str(src)]) == 2


def test_dataset_refuses_lone_surrogate(tmp_path):
    src = tmp_path / "d.jsonl"
    src.write_text('{"id": "a", "input": "x\\udc00"}\n', encoding="utf-8")
    with pytest.raises(InvalidInputError, match="unpaired surrogate"):
        load_dataset(src)
    assert main(["dataset", "validate", str(src)]) == 2


def test_existing_identities_are_unchanged():
    """Pinned from v0.1.0a6 (before this fix); valid data must hash exactly as before."""
    lm = osel.import_lm_eval(FIX / "lm_eval" / "samples_toy_baseline.jsonl", metrics=["acc"])
    assert lm.dataset["identity"] == (
        "sha256:0441ef3f38a793d361af06aaa8219ebbbdacb386973c99d86d19539c068f2779"
    )
    pf = osel.import_promptfoo(FIX / "promptfoo" / "results_baseline.json")
    assert pf.dataset["identity"] == (
        "sha256:b906a4c099b9f064241738a7d48cb1e3278a81a8e9f03e366fe314e70b7569e3"
    )
    assert [e["id"] for e in pf.examples][:3] == ["0-c49827a28217", "1-1a26bba5cbfd",
                                                   "2-7d9bbbdc5a65"]
    assert load_dataset(FIX / "valid.jsonl").identity == (
        "sha256:2fa63ce4774507de260df050b8aed84aa5e53468f6443c049bdb62423f9dd11d"
    )
    assert vars_hash({"q": "caf\u00e9 \u2028 \U0001F600"}) == (
        "5b41cccf0e4618ee5c7c7d211c154c168052b248f98ee2b962de176901aba19d"
    )
    assert _doc_hash({"q": "caf\u00e9 \u2028"}) == (
        "1a26dd72413d46356e52a518573c9ed8912d748208fc651c97da0fa50dea9fb5"
    )
