"""Importing DeepEval test runs (``test_run_<timestamp>.json``, ``.deepeval/.latest_*.json``).

The fixtures in ``tests/fixtures/deepeval/`` follow deepeval's own pydantic models as dumped by
``TestRun.model_dump(by_alias=True, exclude_none=True)`` in deepeval 4.2.4
(``deepeval/test_run/test_run.py``: ``TestRun``; ``deepeval/test_run/api.py``: ``LLMApiTestCase``,
``ConversationalApiTestCase``; ``deepeval/tracing/api.py``: ``MetricData``), and were checked
against 48 ``.latest_test_run.json`` / ``.latest_run_full.json`` files committed to public GitHub
repositories (not copied here). ``test_run_baseline.json`` and ``test_run_current.json`` hold the
same 20 cases; the current run fails 8 cases the baseline passed and passes 1 it failed (exact
McNemar p = 20/512), and its case 19 has an errored GEval metric (no score).
``latest_test_run_mixed.json`` is the ``{"testRunData": ...}`` wrapper with pytest-named cases,
conversational cases and a lower-is-better ``Toxicity`` metric as older deepeval scored it.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

import osel
from osel.cli import main
from osel.errors import InvalidInputError
from osel.importers.deepeval import case_hash

FIX = Path(__file__).parent / "fixtures" / "deepeval"
BASE = FIX / "test_run_baseline.json"
CUR = FIX / "test_run_current.json"
MIXED = FIX / "latest_test_run_mixed.json"
METRICS = {
    "pass", "Answer Relevancy", "Answer Relevancy [pass]",
    "Correctness [GEval]", "Correctness [GEval] [pass]",
}


def _load(path: Path = BASE) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _write(tmp_path: Path, data: Any, name: str = "test_run_case.json") -> Path:
    p = tmp_path / name
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return p


def test_import_builds_a_run_with_pass_and_per_metric_scores():
    rec = osel.import_deepeval(BASE)
    assert set(rec.aggregates) == METRICS
    assert rec.aggregates["pass"]["mean"] == pytest.approx(15 / 20)
    first = rec.examples[0]
    key = {
        "kind": "llm", "input": "What is the capital of France?",
        "expected_output": "Paris is the capital of France.", "context": None,
    }
    assert first["id"] == "test_case_0-" + case_hash(key)[:12]
    assert first["scores"] == {
        "pass": 1.0, "Answer Relevancy": 0.95, "Answer Relevancy [pass]": 1.0,
        "Correctness [GEval]": 0.9, "Correctness [GEval] [pass]": 1.0,
    }
    assert rec.name == "test_run_baseline"
    assert rec.config["importer"] == "deepeval"
    assert rec.config["source"] == "test_run_baseline.json"
    assert rec.config["deepeval_hyperparameters"] == {"model": "gpt-4.1-mini", "prompt": "v1"}
    assert rec.config["lower_is_better"] == []
    assert all(m["higher_is_better"] for m in rec.metrics.values())


def test_two_runs_share_identity_and_give_the_exact_mcnemar_result():
    base, cur = osel.import_deepeval(BASE), osel.import_deepeval(CUR)
    assert base.dataset["identity"] == cur.dataset["identity"]
    comp = osel.compare_runs(base, cur, paired_method="auto")
    m = {r.metric: r for r in comp.metrics}
    assert (m["pass"].discordant_b, m["pass"].discordant_c) == (8, 1)
    assert m["pass"].mcnemar_p == pytest.approx(20 / 512)
    assert m["pass"].delta == pytest.approx(-0.35)
    assert m["Correctness [GEval] [pass]"].paired_method == "exact-binary"


def test_errored_metric_is_a_per_example_error_but_the_case_still_fails():
    rec = osel.import_deepeval(CUR)
    assert rec.aggregates["pass"]["n"] == 20 and rec.aggregates["pass"]["n_errors"] == 0
    for metric in ("Correctness [GEval]", "Correctness [GEval] [pass]"):
        assert rec.aggregates[metric]["n"] == 19
        assert rec.aggregates[metric]["n_errors"] == 1
    assert rec.aggregates["Answer Relevancy"]["n"] == 20


def test_wrapper_file_with_conversational_cases_and_lower_is_better_metric():
    rec = osel.import_deepeval(MIXED, lower_is_better=["Toxicity"])
    assert rec.name == "latest_test_run_mixed"
    assert [e["id"].rsplit("-", 1)[0] for e in rec.examples] == [
        "test_refund[en]", "test_refund[de]", "test_refund[fr]",
        "conversational_test_case_0", "conversational_test_case_1",
    ]
    assert rec.aggregates["pass"]["mean"] == pytest.approx(3 / 5)
    assert rec.metrics["Toxicity"]["higher_is_better"] is False
    assert rec.metrics["Toxicity [pass]"]["higher_is_better"] is True
    assert rec.config["lower_is_better"] == ["Toxicity"]
    assert rec.config["deepeval_identifier"] == "support-bot-v3"
    assert rec.config["deepeval_test_file"] == "test_support_bot.py"
    # metrics that did not run on a case are per-example errors, not zeros
    assert rec.aggregates["Conversation Completeness"]["n"] == 2
    assert rec.aggregates["Toxicity"]["n"] == 3


def test_wrapper_and_bare_test_run_give_the_same_run(tmp_path: Path):
    bare = _write(tmp_path, _load(MIXED)["testRunData"])
    a = osel.import_deepeval(bare, lower_is_better=["Toxicity"])
    b = osel.import_deepeval(MIXED, lower_is_better=["Toxicity"])
    assert a.dataset["identity"] == b.dataset["identity"]


def test_link_only_latest_test_run_is_explained(tmp_path: Path):
    p = _write(tmp_path, {"testRunLink": "https://app.confident-ai.com/x"}, ".latest_test_run.json")
    with pytest.raises(InvalidInputError, match="only a Confident AI link"):
        osel.import_deepeval(p)


def test_identity_ignores_outputs_and_order_but_not_inputs(tmp_path: Path):
    data = _load()
    for c in data["testCases"]:
        c["actualOutput"] = "something else"
        c["retrievalContext"] = ["other retrieved text"]
        c["order"] = 99 - c["order"]
    data["testCases"].reverse()
    base = osel.import_deepeval(BASE).dataset["identity"]
    assert osel.import_deepeval(_write(tmp_path, data)).dataset["identity"] == base
    data["testCases"][3]["expectedOutput"] = "changed"
    assert osel.import_deepeval(_write(tmp_path, data)).dataset["identity"] != base


def test_shifted_default_names_are_not_silently_mispaired(tmp_path: Path):
    """Dropping a default-named case renames every later case, so the runs stop matching."""
    data = _load()
    data["testCases"] = data["testCases"][1:]
    for i, c in enumerate(data["testCases"]):
        c["name"] = f"test_case_{i}"
    with pytest.raises(osel.IncompatibleRunsError, match="dataset changed"):
        osel.compare_runs(osel.import_deepeval(BASE), osel.import_deepeval(_write(tmp_path, data)))


def test_same_name_different_inputs_are_distinct_cases(tmp_path: Path):
    """One pytest test can call assert_test on many inputs: same name, different hash."""
    data = _load()
    for c in data["testCases"]:
        c["name"] = "test_capitals"
    rec = osel.import_deepeval(_write(tmp_path, data))
    assert len({e["id"] for e in rec.examples}) == 20


def test_duplicate_cases_are_invalid(tmp_path: Path):
    data = _load()
    data["testCases"].append(data["testCases"][0])
    with pytest.raises(InvalidInputError, match="'test_case_0' appears more than once"):
        osel.import_deepeval(_write(tmp_path, data))


def test_two_metrics_with_the_same_name_in_a_case_are_invalid(tmp_path: Path):
    data = _load()
    case = data["testCases"][0]
    case["metricsData"].append(dict(case["metricsData"][0]))
    with pytest.raises(InvalidInputError, match="two metrics named 'Answer Relevancy'"):
        osel.import_deepeval(_write(tmp_path, data))


@pytest.mark.parametrize("bad", ["pass", "Answer Relevancy [pass]"])
def test_metric_names_clashing_with_osel_names_are_invalid(tmp_path: Path, bad):
    data = _load()
    data["testCases"][0]["metricsData"].append(
        {"name": bad, "score": 1.0, "threshold": 0.5, "success": True}
    )
    with pytest.raises(InvalidInputError, match="clashes"):
        osel.import_deepeval(_write(tmp_path, data))


def test_missing_case_success_is_an_error_for_pass_only(tmp_path: Path):
    data = _load()
    del data["testCases"][0]["success"]
    rec = osel.import_deepeval(_write(tmp_path, data))
    assert rec.aggregates["pass"]["n_errors"] == 1
    assert rec.aggregates["Answer Relevancy"]["n_errors"] == 0


def test_missing_metric_verdict_is_an_error_for_its_pass_metric(tmp_path: Path):
    data = _load()
    del data["testCases"][0]["metricsData"][0]["success"]
    rec = osel.import_deepeval(_write(tmp_path, data))
    assert rec.aggregates["Answer Relevancy [pass]"]["n_errors"] == 1
    assert rec.aggregates["Answer Relevancy"]["n_errors"] == 0


def test_direction_defaults_to_higher_and_contradictions_are_refused(tmp_path: Path):
    with pytest.raises(InvalidInputError, match="higher-is-better for: 'Toxicity'.*--lower-is-better"):
        osel.import_deepeval(MIXED)
    rec = osel.import_deepeval(MIXED, lower_is_better=["Toxicity"])
    assert rec.metrics["Toxicity"]["higher_is_better"] is False
    rec = osel.import_deepeval(BASE, lower_is_better=["Answer Relevancy"])  # stated: warn only
    assert rec.metrics["Answer Relevancy"]["higher_is_better"] is False
    assert any("'Answer Relevancy'" in w and "direction you gave" in w for w in rec.warnings)
    with pytest.raises(InvalidInputError, match="not a metric"):
        osel.import_deepeval(BASE, lower_is_better="Faithfulness")


def test_direction_does_not_depend_on_the_run_outcome(tmp_path: Path):
    """A zero-tolerance metric gets the same direction in a clean run and a failing one."""
    data = _load(MIXED)["testRunData"]
    for c in data["testCases"]:
        for m in c["metricsData"]:
            if m["name"] == "Toxicity":
                m.update(score=0.0, threshold=0.0, success=True)
    clean = osel.import_deepeval(_write(tmp_path, data))
    assert clean.metrics["Toxicity"]["higher_is_better"] is True  # default, no contradiction
    clean_low = osel.import_deepeval(_write(tmp_path, data), lower_is_better=["Toxicity"])
    data["testCases"][0]["metricsData"][1].update(score=0.4, success=False)
    failing_low = osel.import_deepeval(_write(tmp_path, data), lower_is_better=["Toxicity"])
    assert clean_low.metrics["Toxicity"] == failing_low.metrics["Toxicity"]
    with pytest.raises(InvalidInputError, match="contradict higher-is-better"):
        osel.import_deepeval(_write(tmp_path, data))


def _conversations(order: list[int]) -> dict[str, Any]:
    convs = [
        ("Book a table for two.", "Done, 7pm."),
        ("Cancel my order 42.", "Order 42 cancelled."),
        ("What are your hours?", "9 to 5."),
    ]
    cases = []
    for pos, i in enumerate(order):
        user, bot = convs[i]
        cases.append({
            "name": f"conversational_test_case_{pos}", "success": i != 1, "order": pos,
            "metricsData": [{"name": "Conversation Completeness", "score": 0.2 if i == 1 else 0.9,
                             "threshold": 0.5, "success": i != 1}],
            "turns": [{"role": "user", "content": user, "order": 0},
                      {"role": "assistant", "content": bot, "order": 1}],
        })
    return {"testCases": [], "conversationalTestCases": cases}


def test_reordered_default_named_conversations_are_refused_not_mispaired(tmp_path: Path):
    a = osel.import_deepeval(_write(tmp_path, _conversations([0, 1, 2]), "a.json"))
    b = osel.import_deepeval(_write(tmp_path, _conversations([2, 1, 0]), "b.json"))
    with pytest.raises(osel.IncompatibleRunsError, match="dataset changed"):
        osel.compare_runs(a, b)
    same = osel.import_deepeval(_write(tmp_path, _conversations([0, 1, 2]), "c.json"))
    assert osel.compare_runs(a, same).compatible


def test_assistant_turns_are_not_part_of_the_key(tmp_path: Path):
    data = _conversations([0, 1, 2])
    a = osel.import_deepeval(_write(tmp_path, data, "a.json"))
    for c in data["conversationalTestCases"]:
        c["turns"][1]["content"] = "a different answer"
    assert osel.import_deepeval(_write(tmp_path, data, "b.json")).dataset["identity"] == a.dataset["identity"]


@pytest.mark.parametrize("kind", ["llm", "conversational"])
def test_cases_without_fixed_inputs_are_refused(tmp_path: Path, kind):
    if kind == "llm":
        data = _load()
        c = data["testCases"][4]
        c["input"] = ""
        del c["expectedOutput"]
    else:
        data = _conversations([0, 1, 2])
        data["conversationalTestCases"][1]["turns"] = [
            {"role": "assistant", "content": "Hello!", "order": 0}
        ]
    p = _write(tmp_path, data)
    with pytest.raises(InvalidInputError, match="no fixed inputs"):
        osel.import_deepeval(p)
    assert main(["--store", str(tmp_path / "runs"), "import", "deepeval", str(p)]) == 2


def test_directory_is_explained(tmp_path: Path):
    with pytest.raises(InvalidInputError, match="is a directory"):
        osel.import_deepeval(tmp_path)


def test_missing_bad_and_wrong_files(tmp_path: Path):
    with pytest.raises(InvalidInputError, match="file not found"):
        osel.import_deepeval(tmp_path / "nope.json")
    with pytest.raises(InvalidInputError, match="not valid JSON"):
        osel.import_deepeval(_write(tmp_path, "{not json"))
    with pytest.raises(InvalidInputError, match="JSON object"):
        osel.import_deepeval(_write(tmp_path, "[]"))
    with pytest.raises(InvalidInputError, match="not a DeepEval test run"):
        osel.import_deepeval(_write(tmp_path, {"results": []}))
    with pytest.raises(InvalidInputError, match="no test cases"):
        osel.import_deepeval(_write(tmp_path, {"testCases": [], "conversationalTestCases": []}))
    with pytest.raises(InvalidInputError, match="not a list"):
        osel.import_deepeval(_write(tmp_path, {"testCases": {}}))
    with pytest.raises(InvalidInputError, match="cannot import a int"):
        osel.import_deepeval(3)


@pytest.mark.parametrize(
    ("path", "value", "match"),
    [
        (("success",), "true", "'success'"),
        (("name",), None, "no name"),
        (("metricsData", 0, "score"), "high", "not a finite number"),
        (("metricsData", 0, "threshold"), float("nan"), "not a finite number"),
        (("metricsData", 0, "success"), 1, "not true/false"),
        (("metricsData", 0, "name"), "", "has no name"),
        (("metricsData",), {"a": 1}, "not a list"),
    ],
)
def test_malformed_fields_are_invalid(tmp_path: Path, path, value, match):
    data = _load()
    target: Any = data["testCases"][2]
    for k in path[:-1]:
        target = target[k]
    target[path[-1]] = value
    with pytest.raises(InvalidInputError, match=match):
        osel.import_deepeval(_write(tmp_path, json.dumps(data, allow_nan=True)))


# --- in-memory EvaluationResult -------------------------------------------------------------
# Stand-ins with the attribute names of deepeval's MetricData / TestResult / EvaluationResult.


@dataclass
class _MetricData:
    name: str
    threshold: float | None = None
    success: bool | None = None
    score: float | None = None
    error: str | None = None


@dataclass
class _TestResult:
    name: str
    success: bool
    metrics_data: list[_MetricData] | None
    conversational: bool
    index: int | None = None
    input: str | None = None
    actual_output: str | None = None
    expected_output: str | None = None
    context: list[str] | None = None
    retrieval_context: list[str] | None = None
    turns: list[Any] | None = None


@dataclass
class _Turn:
    role: str
    content: str
    order: int


@dataclass
class _EvaluationResult:
    test_results: list[_TestResult] = field(default_factory=list)
    confident_link: str | None = None
    test_run_id: str | None = None


def _as_evaluation_result(path: Path) -> _EvaluationResult:
    results = []
    for c in _load(path)["testCases"]:
        results.append(_TestResult(
            name=c["name"], success=c["success"], conversational=False, index=c["order"],
            metrics_data=[
                _MetricData(m["name"], m.get("threshold"), m.get("success"), m.get("score"),
                            m.get("error"))
                for m in c["metricsData"]
            ],
            input=c["input"], actual_output=c["actualOutput"],
            expected_output=c.get("expectedOutput"), context=c.get("context"),
            retrieval_context=c.get("retrievalContext"),
        ))
    return _EvaluationResult(results)


def test_evaluation_result_matches_the_file_import():
    from_file = osel.import_deepeval(CUR)
    in_memory = osel.import_deepeval(_as_evaluation_result(CUR), name="v2")
    assert in_memory.name == "v2"
    assert in_memory.dataset["identity"] == from_file.dataset["identity"]
    assert [e["scores"] for e in in_memory.examples] == [e["scores"] for e in from_file.examples]
    comp = osel.compare_runs(osel.import_deepeval(BASE), in_memory, paired_method="auto")
    assert {r.metric: r for r in comp.metrics}["pass"].mcnemar_p == pytest.approx(20 / 512)


def test_list_of_test_results_and_parsed_json_are_accepted():
    ev = _as_evaluation_result(BASE)
    ident = osel.import_deepeval(BASE).dataset["identity"]
    assert osel.import_deepeval(ev.test_results).dataset["identity"] == ident
    assert osel.import_deepeval(_load(BASE)).dataset["identity"] == ident
    with pytest.raises(InvalidInputError, match="not a DeepEval TestResult"):
        osel.import_deepeval([object()])


def _conv_results(order: list[int]) -> _EvaluationResult:
    results = []
    for c in _conversations(order)["conversationalTestCases"]:
        results.append(_TestResult(
            name=c["name"], success=c["success"], conversational=True, index=c["order"],
            metrics_data=[_MetricData(**m) for m in c["metricsData"]],
            turns=[_Turn(**t) for t in c["turns"]],
        ))
    return _EvaluationResult(results)


def test_in_memory_conversations_match_the_file_and_refuse_reordering(tmp_path: Path):
    from_file = osel.import_deepeval(_write(tmp_path, _conversations([0, 1, 2])))
    in_memory = osel.import_deepeval(_conv_results([0, 1, 2]))
    assert in_memory.dataset["identity"] == from_file.dataset["identity"]
    with pytest.raises(osel.IncompatibleRunsError, match="dataset changed"):
        osel.compare_runs(in_memory, osel.import_deepeval(_conv_results([1, 0, 2])))


def test_deepeval_is_not_imported():
    """Run in a fresh interpreter: an installed deepeval's pytest plugin would load it here."""
    import subprocess
    import sys

    src = Path(__file__).resolve().parents[1] / "src"
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import osel; "
        "osel.import_deepeval(sys.argv[2]); print('deepeval' in sys.modules)"
    )
    out = subprocess.run([sys.executable, "-c", code, str(src), str(BASE)],
                         capture_output=True, text=True, check=True).stdout
    assert out.strip() == "False"


def test_name_override():
    assert osel.import_deepeval(BASE, name="prompt-v1").name == "prompt-v1"


# --- CLI -----------------------------------------------------------------------------------------


def test_cli_import_then_compare_and_check(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    store = tmp_path / "runs"
    for src, out in ((BASE, "base.json"), (CUR, "cur.json")):
        assert main(["--store", str(store), "import", "deepeval", str(src), "-o", out]) == 0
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


def test_cli_options_and_json(tmp_path: Path, capsys):
    store = str(tmp_path / "runs")
    assert main(["--store", store, "import", "deepeval", str(MIXED), "--name", "bot",
                 "--lower-is-better", "Toxicity", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["name"] == "bot"


def test_cli_invalid_input_exits_2(tmp_path: Path, capsys):
    store = str(tmp_path / "runs")
    assert main(["--store", store, "import", "deepeval", str(tmp_path / "missing.json")]) == 2
    bad = _write(tmp_path, {"testRunLink": "https://example.invalid"})
    assert main(["--store", store, "import", "deepeval", str(bad)]) == 2
    assert "Confident AI link" in capsys.readouterr().err
    assert main(["--store", store, "import", "deepeval", str(BASE),
                 "--lower-is-better", "Nope"]) == 2


def test_imported_run_matches_published_schema():
    jsonschema = pytest.importorskip("jsonschema")
    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schemas" / "run-record-v1.schema.json").read_text(encoding="utf-8"))
    for path in (CUR, MIXED):
        rec = osel.import_deepeval(path, lower_is_better=["Toxicity"] if path == MIXED else ())
        jsonschema.Draft202012Validator(schema).validate(json.loads(json.dumps(rec.to_dict())))


def _band_run() -> dict[str, Any]:
    """A band metric (passes when 0.4 <= score <= 0.6) and a plainly lower-is-better one."""
    data = _load()
    for i, c in enumerate(data["testCases"][:6]):
        s = (0.5, 0.9, 0.1, 0.45, 0.95, 0.55)[i]
        c["metricsData"].append({"name": "Length Band", "score": s, "threshold": 0.4,
                                 "success": 0.4 <= s <= 0.6})
        tox = (0.0, 0.8, 0.1, 0.9, 0.2, 0.0)[i]
        c["metricsData"].append({"name": "Toxicity", "score": tox, "threshold": 0.5,
                                 "success": tox <= 0.5})
    return data


def test_all_contradicting_metrics_are_listed_at_once(tmp_path: Path, capsys):
    p = _write(tmp_path, _band_run())
    with pytest.raises(InvalidInputError) as info:
        osel.import_deepeval(p)
    msg = str(info.value)
    assert "'Length Band'" in msg and "'Toxicity'" in msg
    assert "--lower-is-better" in msg and "--higher-is-better" in msg
    assert main(["--store", str(tmp_path / "runs"), "import", "deepeval", str(p)]) == 2


def test_higher_is_better_states_the_direction_and_skips_the_check(tmp_path: Path, capsys):
    p = _write(tmp_path, _band_run())
    rec = osel.import_deepeval(p, higher_is_better=["Length Band"], lower_is_better=["Toxicity"])
    assert rec.metrics["Length Band"]["higher_is_better"] is True
    assert rec.metrics["Toxicity"]["higher_is_better"] is False
    assert any("'Length Band'" in w and "direction you gave" in w for w in rec.warnings)
    assert not any("'Toxicity'" in w and "direction you gave" in w for w in rec.warnings)
    assert main(["--store", str(tmp_path / "runs"), "import", "deepeval", str(p),
                 "--higher-is-better", "Length Band", "--lower-is-better", "Toxicity"]) == 0


def test_a_metric_in_both_direction_lists_is_invalid(tmp_path: Path):
    with pytest.raises(InvalidInputError, match="both"):
        osel.import_deepeval(BASE, lower_is_better=["Answer Relevancy"],
                             higher_is_better=["Answer Relevancy"])
    assert main(["--store", str(tmp_path / "runs"), "import", "deepeval", str(BASE),
                 "--lower-is-better", "Answer Relevancy",
                 "--higher-is-better", "Answer Relevancy"]) == 2
    with pytest.raises(InvalidInputError, match="--higher-is-better 'Nope' is not a metric"):
        osel.import_deepeval(BASE, higher_is_better=["Nope"])


@pytest.mark.parametrize(
    "text",
    [
        '{"testCases": [{"name": "a", "input": "x", "score": 1' + "0" * 5000 + "}]}",
        '{"testCases": [{"name": "a", "input": "\\ud800"}]}',
        '{"testCases": ' + "[" * 100000 + "]" * 100000 + "}",
    ],
    ids=["huge-int", "lone-surrogate", "deep-nesting"],
)
def test_hostile_json_exits_2(tmp_path: Path, text):
    p = _write(tmp_path, text)
    with pytest.raises(InvalidInputError):
        osel.import_deepeval(p)
    assert main(["--store", str(tmp_path / "runs"), "import", "deepeval", str(p)]) == 2


def test_lone_surrogate_in_memory_is_invalid():
    ev = _as_evaluation_result(BASE)
    ev.test_results[0].name = "bad\ud800"
    with pytest.raises(InvalidInputError, match="not valid Unicode"):
        osel.import_deepeval(ev)


def test_identical_default_named_cases_warn(tmp_path: Path):
    data = _load()
    twin = dict(data["testCases"][0], name="test_case_20", order=20)
    data["testCases"].append(twin)
    rec = osel.import_deepeval(_write(tmp_path, data))
    assert any(w.startswith("2 test cases have the same inputs") for w in rec.warnings)
    assert not any("same inputs" in w for w in osel.import_deepeval(BASE).warnings)
