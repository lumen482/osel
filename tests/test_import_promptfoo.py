"""Importing promptfoo results files (``promptfoo eval -o results.json``) as osel runs.

The fixtures in ``tests/fixtures/promptfoo/`` follow promptfoo's own types (promptfoo/promptfoo
``src/types/index.ts``: ``OutputFile``, ``EvaluateSummaryV3``, ``EvaluateResult``,
``GradingResult``, ``CompletedPrompt``; ``src/util/output.ts``: ``createOutputData``), as written
by promptfoo 0.128.0. ``results_baseline.json`` and ``results_current.json`` hold the same 20 tests;
the current run loses 8 tests the baseline passed and gains 1 (exact McNemar p = 20/512), and its
test 19 is a provider error. ``results_multi.json`` has 2 providers x 2 prompts = 4 columns.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import osel
from osel.cli import main
from osel.errors import InvalidInputError
from osel.importers.promptfoo import vars_hash

FIX = Path(__file__).parent / "fixtures" / "promptfoo"
BASE = FIX / "results_baseline.json"
CUR = FIX / "results_current.json"
MULTI = FIX / "results_multi.json"


def _load(path: Path = BASE) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _write(tmp_path: Path, data: Any, name: str = "results_case.json") -> Path:
    p = tmp_path / name
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return p


def test_import_builds_a_run_with_pass_score_and_named_metrics():
    rec = osel.import_promptfoo(BASE)
    assert set(rec.aggregates) == {"pass", "score", "accuracy", "brevity"}
    assert rec.aggregates["pass"]["mean"] == pytest.approx(15 / 20)
    assert rec.aggregates["score"]["mean"] == pytest.approx(0.875)
    first = rec.examples[0]
    assert first["id"] == "0-" + vars_hash({"country": "France"})[:12]
    assert first["scores"] == {"pass": 1.0, "score": 1.0, "accuracy": 1.0, "brevity": 1.0}
    assert rec.name == "results_baseline"
    assert rec.config["importer"] == "promptfoo"
    assert rec.config["source"] == "results_baseline.json"
    assert rec.config["promptfoo_version"] == "0.128.0"
    assert rec.config["promptfoo_results_version"] == 3
    assert rec.config["column"] == {"index": 0, "prompt": "concise", "provider": "openai:gpt-4o-mini"}


def test_two_runs_share_identity_and_give_the_exact_mcnemar_result():
    base, cur = osel.import_promptfoo(BASE), osel.import_promptfoo(CUR)
    assert base.dataset["identity"] == cur.dataset["identity"]
    comp = osel.compare_runs(base, cur, paired_method="auto")
    m = {r.metric: r for r in comp.metrics}["pass"]
    assert (m.discordant_b, m.discordant_c) == (8, 1)
    assert m.mcnemar_p == pytest.approx(20 / 512)
    assert m.delta == pytest.approx(-0.35)


def test_error_rows_fail_pass_and_leave_named_metrics_unscored():
    rec = osel.import_promptfoo(CUR)
    assert rec.aggregates["pass"]["n"] == 20
    assert rec.aggregates["accuracy"]["n"] == 19
    assert rec.aggregates["accuracy"]["n_errors"] == 1


def test_multi_column_file_lists_columns_and_needs_a_choice():
    with pytest.raises(InvalidInputError) as info:
        osel.import_promptfoo(MULTI)
    msg = str(info.value)
    assert "4 matching" in msg
    assert "[3] prompt 'verbose' x provider 'openai:gpt-4.1-nano' (3 tests)" in msg


@pytest.mark.parametrize(
    ("kwargs", "index"),
    [
        ({"column": 2}, 2),
        ({"prompt": "verbose", "provider": "mini"}, 1),
        ({"prompt": "verbose", "provider": "openai:gpt-4o-mini"}, 1),  # id as well as label
        ({"prompt": "concise", "provider": "openai:gpt-4.1-nano"}, 2),
    ],
)
def test_column_selection(kwargs, index):
    rec = osel.import_promptfoo(MULTI, **kwargs)
    assert rec.config["column"]["index"] == index
    assert rec.name == f"results_multi[{index}]"
    assert rec.aggregates["pass"]["n"] == 3


def test_columns_of_one_file_share_identity_and_compare():
    a = osel.import_promptfoo(MULTI, column=0)
    b = osel.import_promptfoo(MULTI, column=3)
    assert a.dataset["identity"] == b.dataset["identity"]
    assert osel.compare_runs(a, b).compatible


def test_partial_selection_that_is_still_ambiguous_or_empty():
    with pytest.raises(InvalidInputError, match="2 matching"):
        osel.import_promptfoo(MULTI, prompt="verbose")
    with pytest.raises(InvalidInputError, match="no column"):
        osel.import_promptfoo(MULTI, provider="anthropic:claude")
    with pytest.raises(InvalidInputError, match="no column"):
        osel.import_promptfoo(MULTI, column=9)
    with pytest.raises(InvalidInputError, match="integer"):
        osel.import_promptfoo(MULTI, column="1")  # type: ignore[arg-type]


def test_identity_ignores_prompt_and_provider_but_not_the_tests(tmp_path: Path):
    data = _load()
    for r in data["results"]["results"]:
        r["prompt"]["raw"] = "a different prompt"
        r["provider"] = {"id": "other:model"}
    same = osel.import_promptfoo(_write(tmp_path, data)).dataset["identity"]
    base = osel.import_promptfoo(BASE).dataset["identity"]
    assert same == base
    data["results"]["results"][4]["vars"] = {"country": "Mexico"}
    assert osel.import_promptfoo(_write(tmp_path, data)).dataset["identity"] != base


def test_reordered_tests_are_not_silently_mispaired(tmp_path: Path):
    """Swapping two tests' testIdx changes their IDs, so the runs no longer share identity."""
    data = _load()
    rows = data["results"]["results"]
    rows[0]["testIdx"], rows[1]["testIdx"] = 1, 0
    moved = osel.import_promptfoo(_write(tmp_path, data))
    assert moved.dataset["identity"] != osel.import_promptfoo(BASE).dataset["identity"]
    with pytest.raises(osel.IncompatibleRunsError, match="dataset changed"):
        osel.compare_runs(osel.import_promptfoo(BASE), moved)


def test_vars_fall_back_to_test_case_and_hash_is_key_order_free(tmp_path: Path):
    data = _load()
    for r in data["results"]["results"]:
        del r["vars"]
    assert (
        osel.import_promptfoo(_write(tmp_path, data)).dataset["identity"]
        == osel.import_promptfoo(BASE).dataset["identity"]
    )
    assert vars_hash({"a": 1, "b": "x"}) == vars_hash({"b": "x", "a": 1})


def test_without_grading_result_the_result_score_is_used(tmp_path: Path):
    data = _load()
    r = data["results"]["results"][0]
    r["gradingResult"], r["score"] = None, 0.25
    rec = osel.import_promptfoo(_write(tmp_path, data))
    assert rec.examples[0]["scores"]["score"] == 0.25


def test_named_scores_fall_back_to_the_grading_result(tmp_path: Path):
    data = _load()
    for r in data["results"]["results"]:
        del r["namedScores"]
    assert set(osel.import_promptfoo(_write(tmp_path, data)).aggregates) == {
        "pass", "score", "accuracy", "brevity",
    }


def test_version_2_summary_is_accepted(tmp_path: Path):
    data = _load()
    summary = data["results"]
    summary["version"] = 2
    summary["table"] = {"head": {"prompts": summary.pop("prompts"), "vars": ["country"]}, "body": []}
    rec = osel.import_promptfoo(_write(tmp_path, data))
    assert rec.config["promptfoo_results_version"] == 2
    assert rec.config["column"]["prompt"] == "concise"


@pytest.mark.parametrize("version", [1, 4, None, "3", True])
def test_unsupported_versions_are_rejected(tmp_path: Path, version):
    data = _load()
    data["results"]["version"] = version
    with pytest.raises(InvalidInputError, match="version"):
        osel.import_promptfoo(_write(tmp_path, data))


def test_missing_bad_and_wrong_files(tmp_path: Path):
    with pytest.raises(InvalidInputError, match="file not found"):
        osel.import_promptfoo(tmp_path / "nope.json")
    with pytest.raises(InvalidInputError, match="not valid JSON"):
        osel.import_promptfoo(_write(tmp_path, "{not json"))
    with pytest.raises(InvalidInputError, match="JSON Lines"):
        osel.import_promptfoo(_write(tmp_path, '{"a": 1}\n{"b": 2}\n'))
    with pytest.raises(InvalidInputError, match="JSON object"):
        osel.import_promptfoo(_write(tmp_path, "[]"))
    with pytest.raises(InvalidInputError, match="not a promptfoo results file"):
        osel.import_promptfoo(_write(tmp_path, {"results": [1, 2]}))


def test_empty_results_are_invalid(tmp_path: Path):
    data = _load()
    data["results"]["results"] = []
    with pytest.raises(InvalidInputError, match="no results"):
        osel.import_promptfoo(_write(tmp_path, data))


def test_duplicate_rows_are_invalid(tmp_path: Path):
    data = _load()
    rows = data["results"]["results"]
    rows.append(rows[0])
    with pytest.raises(InvalidInputError, match="testIdx 0 appears more than once"):
        osel.import_promptfoo(_write(tmp_path, data))


def test_repeated_runs_are_refused(tmp_path: Path):
    data = _load()
    for r in data["results"]["results"]:
        r["repeatGroupId"], r["repeatIndex"] = f"test-{r['testIdx']}-vars-0", 0
    with pytest.raises(InvalidInputError, match="--repeat"):
        osel.import_promptfoo(_write(tmp_path, data))


def _pre_0125_repeated() -> dict[str, Any]:
    """A promptfoo < 0.125 --repeat 2 file: no repeatGroupId, each repetition its own testIdx."""
    data = _load()
    rows = data["results"]["results"][:5]
    again = json.loads(json.dumps(rows))
    for r in again:
        r["testIdx"] += 5
    data["results"]["results"] = rows + again
    return data


def test_repeat_count_in_config_is_refused_for_pre_0125_files(tmp_path: Path):
    data = _pre_0125_repeated()
    data["config"]["evaluateOptions"] = {"repeat": 3}
    with pytest.raises(InvalidInputError, match="--repeat"):
        osel.import_promptfoo(_write(tmp_path, data))
    assert main(["--store", str(tmp_path / "runs"), "import", "promptfoo",
                 str(_write(tmp_path, data))]) == 2


def test_repeat_in_command_line_options_is_refused(tmp_path: Path):
    data = _pre_0125_repeated()
    data["config"]["commandLineOptions"] = {"repeat": 2}
    with pytest.raises(InvalidInputError, match="--repeat"):
        osel.import_promptfoo(_write(tmp_path, data))
    data["config"]["commandLineOptions"] = {"repeat": 1}
    assert any("share their vars" in w for w in osel.import_promptfoo(_write(tmp_path, data)).warnings)


def test_repeat_of_one_in_config_is_not_refused(tmp_path: Path):
    data = _load()
    data["config"]["evaluateOptions"] = {"repeat": 1}
    assert osel.import_promptfoo(_write(tmp_path, data)).aggregates["pass"]["n"] == 20


def test_pre_0125_repeats_without_config_import_with_a_warning(tmp_path: Path):
    rec = osel.import_promptfoo(_write(tmp_path, _pre_0125_repeated()))
    assert rec.aggregates["pass"]["n"] == 10
    assert any("10 tests in column 0 share their vars" in w for w in rec.warnings)


def test_duplicate_vars_only_warn(tmp_path: Path):
    """Red-team or multi-assertion suites can legitimately repeat vars."""
    data = _load()
    data["results"]["results"][1]["vars"] = {"country": "France"}
    rec = osel.import_promptfoo(_write(tmp_path, data))
    assert rec.aggregates["pass"]["n"] == 20
    assert any("2 tests in column 0 share their vars" in w for w in rec.warnings)
    assert not any("share their vars" in w for w in osel.import_promptfoo(BASE).warnings)


def test_long_unlabeled_prompts_are_truncated_in_the_column_list(tmp_path: Path):
    data = _load(MULTI)
    for p in data["results"]["prompts"]:
        del p["label"]
        p["raw"] = "x" * 200
    for r in data["results"]["results"]:
        del r["prompt"]["label"]
    with pytest.raises(InvalidInputError) as info:
        osel.import_promptfoo(_write(tmp_path, data))
    assert "'" + "x" * 80 + "\u2026'" in str(info.value)
    assert "x" * 81 not in str(info.value)


@pytest.mark.parametrize("field", ["testIdx", "promptIdx"])
@pytest.mark.parametrize("bad", [None, -1, 1.5, True, "0"])
def test_bad_indices_are_invalid(tmp_path: Path, field, bad):
    data = _load()
    data["results"]["results"][3][field] = bad
    with pytest.raises(InvalidInputError, match=field):
        osel.import_promptfoo(_write(tmp_path, data))


@pytest.mark.parametrize("bad", [None, "true", 1])
def test_non_boolean_success_is_invalid(tmp_path: Path, bad):
    data = _load()
    data["results"]["results"][0]["success"] = bad
    with pytest.raises(InvalidInputError, match="'success'"):
        osel.import_promptfoo(_write(tmp_path, data))


def test_huge_and_non_finite_scores_are_invalid_input(tmp_path: Path):
    text = BASE.read_text(encoding="utf-8").replace('"score": 1.0,', '"score": 1' + "0" * 400 + ",", 1)
    with pytest.raises(InvalidInputError, match="not a finite number"):
        osel.import_promptfoo(_write(tmp_path, text))
    for value in ("NaN", "Infinity", "null", '"high"'):
        data = _load()
        data["results"]["results"][0]["gradingResult"]["score"] = "__X__"
        text = json.dumps(data).replace('"__X__"', value)
        with pytest.raises(InvalidInputError, match="not a finite number"):
            osel.import_promptfoo(_write(tmp_path, text))
    data = _load()
    data["results"]["results"][0]["namedScores"]["accuracy"] = None
    with pytest.raises(InvalidInputError, match="named metric 'accuracy'"):
        osel.import_promptfoo(_write(tmp_path, data))


def test_named_metric_clashing_with_builtin_is_invalid(tmp_path: Path):
    data = _load()
    data["results"]["results"][0]["namedScores"]["pass"] = 1
    with pytest.raises(InvalidInputError, match="clashes"):
        osel.import_promptfoo(_write(tmp_path, data))


def test_name_override():
    assert osel.import_promptfoo(BASE, name="gpt-4o-mini").name == "gpt-4o-mini"


def test_cli_import_then_compare_and_check(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    store = tmp_path / "runs"
    for src, out in ((BASE, "base.json"), (CUR, "cur.json")):
        assert main(["--store", str(store), "import", "promptfoo", str(src), "-o", out]) == 0
    out = capsys.readouterr().out
    assert "Saved run" in out and "base.json" in out
    assert len(list(store.glob("*.json"))) == 2
    assert main(["compare", "base.json", "cur.json", "--paired-method", "auto"]) == 0
    assert "flips 8 worse, 1 better; McNemar exact p = 0.03906" in capsys.readouterr().out
    code = main(["check", "--baseline", "base.json", "--current", "cur.json",
                 "--require-ci", "--paired-method", "auto", "--json"])
    assert code == 1
    report = json.loads(capsys.readouterr().out)
    pass_row = [m for m in report["comparison"]["metrics"] if m["metric"] == "pass"][0]
    assert pass_row["mcnemar_p"] == pytest.approx(0.0390625)
    assert pass_row["paired_ci_high"] < 0


def test_cli_column_options_and_json(tmp_path: Path, capsys):
    store = str(tmp_path / "runs")
    assert main(["--store", store, "import", "promptfoo", str(MULTI),
                 "--prompt", "verbose", "--provider", "mini", "--json"]) == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["name"] == "results_multi[1]"
    assert main(["--store", store, "import", "promptfoo", str(MULTI), "--column", "3",
                 "--name", "nano-verbose", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["name"] == "nano-verbose"


def test_cli_invalid_input_exits_2(tmp_path: Path, capsys):
    assert main(["--store", str(tmp_path / "runs"), "import", "promptfoo", str(MULTI)]) == 2
    err = capsys.readouterr().err
    assert "--column" in err and "[0] prompt 'concise'" in err
    assert main(["import", "promptfoo", str(tmp_path / "missing.json")]) == 2


def test_imported_run_matches_published_schema():
    jsonschema = pytest.importorskip("jsonschema")
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas" / "run-record-v1.schema.json").read_text(encoding="utf-8"))
    rec = osel.import_promptfoo(CUR)
    jsonschema.Draft202012Validator(schema).validate(json.loads(json.dumps(rec.to_dict())))
