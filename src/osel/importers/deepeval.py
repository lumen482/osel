"""Import DeepEval test runs (confident-ai/deepeval) as osel runs.

DeepEval writes every ``evaluate()`` / ``deepeval test run`` locally, without Confident AI, as its
``TestRun`` pydantic model dumped with ``by_alias=True, exclude_none=True``
(``deepeval/test_run/test_run.py``, ``deepeval/evaluate/local_store.py``):

- ``test_run_<YYYYMMDD_HHMMSS>.json`` in ``DEEPEVAL_RESULTS_FOLDER`` (or ``evaluate(...,
  display_config=DisplayConfig(results_folder=...))``), one file per run;
- ``.deepeval/.latest_run_full.json``, overwritten by each run (deepeval 3.x and later);
- ``.deepeval/.latest_test_run.json`` = ``{"testRunData": TestRun}`` when not logged in to
  Confident AI (when logged in it holds only ``{"testRunLink": ...}``).

A ``TestRun`` has ``testCases`` (``LLMApiTestCase``: ``name``, ``input``, ``expectedOutput``,
``context``, ``success``, ``metricsData``, ``order``, ...) and ``conversationalTestCases``
(``ConversationalApiTestCase``: ``name``, ``scenario``, ``expectedOutcome``, ``turns``, ...).
Each ``metricsData`` entry is a ``MetricData``: ``name``, ``score``, ``threshold``, ``success``,
``error``, ``flaky``, ``strictMode``, ``reason``, ...

In memory, ``evaluate()`` returns an ``EvaluationResult`` whose ``test_results`` are
``TestResult`` dataclasses (``name``, ``success``, ``metrics_data``, ``conversational``,
``input``, ``expected_output``, ``context``, ...). :func:`import_deepeval` accepts those too,
without importing deepeval.

Pairing key. Each test case becomes one example whose ID is ``"<name>-<h>"``: ``name`` is
DeepEval's test-case name (``LLMTestCase(name=...)``, the golden's name, the pytest test name under
``deepeval test run``, or ``test_case_<position>`` by default) and ``h`` is the first 12 hex digits
of the SHA-256 of the case's fixed inputs as canonical JSON: for single-turn cases ``input``,
``expected_output`` and ``context``; for conversational cases the contents of the user turns, in order.
A case whose fixed inputs are all empty is refused: it could only be paired by its position-based
name. Outputs of the system under test (``actual_output``, ``retrieval_context``,
``tools_called``, assistant turns) are *not* part of the key: they are what changes
between the two runs being compared. ``order`` is not used: under ``deepeval test run`` it follows
execution order. The name alone is not enough (the default name is a position, and one pytest test
can call ``assert_test`` on many inputs); the hash alone cannot tell apart two cases with the same
inputs but different names. A changed or reordered default-named test list gives different IDs, so
osel refuses the comparison ("dataset changed") instead of pairing the wrong cases.

osel does not re-grade anything. Per example it imports ``pass`` (DeepEval's test-case
``success``) and, for every metric ``M``, ``M`` (the score) and ``M [pass]`` (1 if the metric's
``success``, else 0). A metric that errored (no score) is a per-example error for ``M`` and
``M [pass]``.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from osel.errors import InvalidInputError, MetricError
from osel.record import RunRecord
from osel.schema import Example

_METRIC_REF = "osel.importers.deepeval:DeepEvalScore"
_PASS = "pass"  # noqa: S105 - a metric name, not a password
_PASS_SUFFIX = " [pass]"  # noqa: S105
_DEFAULT_NAME = re.compile(r"(conversational_)?test_case_\d+")


class DeepEvalScore:
    """A metric that returns a score computed by DeepEval.

    The prediction for each example is a mapping that contains the score under the metric's name;
    a missing score (the metric errored, or did not run on this case) is a per-example error.
    """

    version = "deepeval-1"

    def __init__(self, name: str, higher_is_better: bool = True) -> None:
        self.name = name
        self.higher_is_better = bool(higher_is_better)

    def score(self, prediction: Any, example: Example) -> float:
        try:
            value = prediction["scores"][self.name]
        except (KeyError, TypeError) as exc:
            raise MetricError(f"no DeepEval score for {self.name!r}: {exc}") from exc
        if value is None:
            errors = prediction.get("errors", {}) if isinstance(prediction, dict) else {}
            reason = errors.get(self.name)
            detail = f": {reason}" if reason else ""
            raise MetricError(f"DeepEval metric {self.name!r} has no score{detail}")
        return float(value)


def case_hash(fields: Mapping[str, Any]) -> str:
    """SHA-256 of a test case's fixed inputs as canonical JSON (sorted keys, no whitespace)."""
    text = json.dumps(
        dict(fields), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- reading ---------------------------------------------------------------------------------


def _read(path: Path, encoding: str) -> dict[str, Any]:
    if path.is_dir():
        raise InvalidInputError(
            f"{path} is a directory; give one test_run_<timestamp>.json file from it"
        )
    try:
        text = path.read_text(encoding=encoding)
    except FileNotFoundError:
        raise InvalidInputError(f"file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise InvalidInputError(f"cannot read {path}: {exc}") from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InvalidInputError(f"{path}: not valid JSON ({exc.msg})") from None
    except ValueError as exc:  # e.g. an integer with more digits than Python allows
        raise InvalidInputError(f"{path}: not valid JSON ({exc})") from None
    except RecursionError:
        raise InvalidInputError(f"{path}: JSON is nested too deeply") from None
    if not isinstance(data, dict):
        raise InvalidInputError(f"{path}: expected a JSON object (a DeepEval test run)")
    return data


def _unwrap(data: dict[str, Any], where: str) -> dict[str, Any]:
    if "testRunData" in data:
        inner = data["testRunData"]
        if not isinstance(inner, dict):
            raise InvalidInputError(f"{where}: 'testRunData' is not an object")
        return inner
    if "testCases" not in data and "conversationalTestCases" not in data:
        if "testRunLink" in data:
            raise InvalidInputError(
                f"{where} holds only a Confident AI link (the run was uploaded); import "
                ".deepeval/.latest_run_full.json or a test_run_<timestamp>.json file from "
                "DEEPEVAL_RESULTS_FOLDER instead"
            )
        raise InvalidInputError(
            f"{where}: not a DeepEval test run (no 'testCases' or 'conversationalTestCases'); "
            "set DEEPEVAL_RESULTS_FOLDER and import a test_run_<timestamp>.json file"
        )
    return data


def _number(value: Any, what: str, where: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError:
            number = math.inf
        if math.isfinite(number):
            return number
    raise InvalidInputError(f"{what} for {where} is {value!r}, not a finite number")


def _bool(value: Any, what: str, where: str) -> bool | None:
    if value is None or isinstance(value, bool):
        return value
    raise InvalidInputError(f"{what} for {where} is {value!r}, not true/false")


def _get(obj: Any, *names: str) -> Any:
    """A field from a JSON object (camelCase alias) or a deepeval object (snake_case attribute)."""
    if isinstance(obj, Mapping):
        for n in names:
            if n in obj:
                return obj[n]
        return None
    for n in names:
        if hasattr(obj, n):
            return getattr(obj, n)
    return None


class _Case:
    def __init__(self, kind: str, name: str, success: bool | None, key: dict[str, Any],
                 metrics: list[dict[str, Any]], output: Any, has_spans: bool) -> None:
        self.kind = kind
        self.name = name
        self.success = success
        self.key = key
        self.metrics = metrics
        self.output = output
        self.has_spans = has_spans


def _metric(obj: Any, where: str) -> dict[str, Any]:
    name = _get(obj, "name")
    if not isinstance(name, str) or not name:
        raise InvalidInputError(f"a metric of {where} has no name")
    mwhere = f"metric {name!r} of {where}"
    error = _get(obj, "error")
    return {
        "name": name,
        "score": _number(_get(obj, "score"), "score", mwhere),
        "threshold": _number(_get(obj, "threshold"), "threshold", mwhere),
        "success": _bool(_get(obj, "success"), "'success'", mwhere),
        "error": error if isinstance(error, str) else None,
    }


def _case(obj: Any, kind: str, pos: int) -> _Case:
    name = _get(obj, "name")
    where = f"{kind} test case {pos}"
    if not isinstance(name, str) or not name:
        raise InvalidInputError(f"{where} has no name")
    where = f"test case {name!r}"
    if kind == "conversational":
        key = {"kind": kind, "user_turns": _user_turns(_get(obj, "turns"), where)}
        output = None
    else:
        key = {
            "kind": kind,
            "input": _get(obj, "input"),
            "expected_output": _get(obj, "expectedOutput", "expected_output"),
            "context": _get(obj, "context"),
        }
        output = _get(obj, "actualOutput", "actual_output")
    if not any(v not in (None, "", []) for k, v in key.items() if k != "kind"):
        raise InvalidInputError(
            f"{where} has no fixed inputs ("
            + ("no user turns" if kind == "conversational" else "no input, expected output or context")
            + "), so osel could only pair it by its position-based name; refusing rather than "
            "risk mis-pairing"
        )
    raw_metrics = _get(obj, "metricsData", "metrics_data")
    if raw_metrics is None:
        raw_metrics = []
    if not isinstance(raw_metrics, (list, tuple)):
        raise InvalidInputError(f"'metricsData' of {where} is not a list")
    metrics = [_metric(m, where) for m in raw_metrics]
    seen: set[str] = set()
    for m in metrics:
        if m["name"] in seen:
            raise InvalidInputError(
                f"{where} has two metrics named {m['name']!r}; give each metric a distinct name "
                "(e.g. GEval(name=...)) so their scores can be told apart"
            )
        seen.add(m["name"])
    trace = _get(obj, "trace")
    return _Case(
        kind=kind,
        name=name,
        success=_bool(_get(obj, "success"), "'success'", where),
        key=key,
        metrics=metrics,
        output=output if isinstance(output, str) else None,
        has_spans=isinstance(trace, Mapping) and bool(trace),
    )


def _user_turns(turns: Any, where: str) -> list[str]:
    """The user turns' contents, in order: the conversation's fixed inputs (assistant turns are
    outputs of the system under test)."""
    if turns is None:
        return []
    if not isinstance(turns, (list, tuple)):
        raise InvalidInputError(f"'turns' of {where} is not a list")
    indexed = []
    for pos, turn in enumerate(turns):
        role = _get(turn, "role")
        if role != "user":
            continue
        order = _get(turn, "order")
        content = _get(turn, "content")
        indexed.append((order if isinstance(order, int) and not isinstance(order, bool) else pos,
                        pos, content if isinstance(content, str) else str(content)))
    return [c for _, _, c in sorted(indexed)]


def _cases_from_run(run: dict[str, Any], where: str) -> list[_Case]:
    cases: list[_Case] = []
    for field, kind in (("testCases", "llm"), ("conversationalTestCases", "conversational")):
        rows = run.get(field)
        if rows is None:
            continue
        if not isinstance(rows, list):
            raise InvalidInputError(f"{where}: '{field}' is not a list")
        for pos, row in enumerate(rows):
            if not isinstance(row, dict):
                raise InvalidInputError(f"{where}: {field}[{pos}] is not an object")
            cases.append(_case(row, kind, pos))
    return cases


def _cases_from_results(results: Iterable[Any]) -> list[_Case]:
    cases: list[_Case] = []
    for pos, r in enumerate(results):
        if not hasattr(r, "name") or not hasattr(r, "metrics_data"):
            raise InvalidInputError(
                f"test_results[{pos}] is a {type(r).__name__}, not a DeepEval TestResult"
            )
        kind = "conversational" if getattr(r, "conversational", False) else "llm"
        cases.append(_case(r, kind, pos))
    return cases


# --- metric direction --------------------------------------------------------------------------


def _contradiction(cases: list[_Case], name: str, higher: bool) -> str | None:
    """The first case whose DeepEval verdict contradicts the direction, described; else None."""
    for c in cases:
        for m in c.metrics:
            if m["name"] != name:
                continue
            s, t, ok = m["score"], m["threshold"], m["success"]
            if s is None or t is None or ok is None or s == t or m["error"]:
                continue
            if ok != ((s > t) if higher else (s < t)):
                verdict = "passed" if ok else "failed"
                side = "above" if s > t else "below"
                return (
                    f"{name!r} (DeepEval {verdict} test case {c.name!r} with score {s} {side} "
                    f"its threshold {t})"
                )
    return None


def _check_encodable(data: Any, where: str) -> None:
    """Refuse lone surrogates and pathologically deep nesting up front (they break hashing)."""
    try:
        json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
    except UnicodeEncodeError:
        raise InvalidInputError(
            f"{where}: contains text that is not valid Unicode (a lone surrogate)"
        ) from None
    except RecursionError:
        raise InvalidInputError(f"{where}: nested too deeply") from None
    except ValueError as exc:
        raise InvalidInputError(f"{where}: {exc}") from None


# --- public API ----------------------------------------------------------------------------------


def import_deepeval(
    source: Any,
    *,
    name: str | None = None,
    lower_is_better: Iterable[str] = (),
    higher_is_better: Iterable[str] = (),
    encoding: str = "utf-8",
) -> RunRecord:
    """Build a run record from a DeepEval test run (not saved).

    ``source``: a path to a DeepEval test-run JSON file (``test_run_<timestamp>.json`` from
    ``DEEPEVAL_RESULTS_FOLDER``, ``.deepeval/.latest_run_full.json`` or
    ``.deepeval/.latest_test_run.json``); the parsed JSON object; an ``EvaluationResult`` returned
    by ``deepeval.evaluate(...)``; or a list of its ``TestResult`` objects.
    ``lower_is_better``: metric names whose score is better when lower (default: higher is
    better). ``higher_is_better``: metric names stated to be better when higher. For a metric in
    neither list, a direction contradicted by DeepEval's own verdicts (``score``, ``threshold``,
    ``success``) is refused; for a metric named in either list it is only a warning (use this for
    metrics whose pass rule is not a plain threshold, e.g. a band).
    """
    from osel.runner import evaluate

    src_name: str | None = None
    meta: dict[str, Any] = {}
    if isinstance(source, (str, Path)):
        src = Path(source)
        data = _unwrap(_read(src, encoding), str(src))
        _check_encodable(data, str(src))
        cases = _cases_from_run(data, str(src))
        src_name = src.name
        default_name = src.stem.lstrip(".") or "deepeval"
        meta = data
    elif isinstance(source, Mapping):
        data = _unwrap(dict(source), "test run")
        _check_encodable(data, "test run")
        cases = _cases_from_run(data, "test run")
        default_name = "deepeval"
        meta = data
    elif hasattr(source, "test_results"):
        cases = _cases_from_results(source.test_results or [])
        default_name = "deepeval"
        test_run_id = getattr(source, "test_run_id", None)
        meta = {"testRunId": test_run_id} if isinstance(test_run_id, str) else {}
    elif isinstance(source, (list, tuple)):
        cases = _cases_from_results(source)
        default_name = "deepeval"
    else:
        raise InvalidInputError(
            f"cannot import a {type(source).__name__}: give a DeepEval test-run JSON path, an "
            "EvaluationResult from deepeval.evaluate(...), or a list of its TestResult objects"
        )
    if not cases:
        raise InvalidInputError("the DeepEval test run has no test cases")
    for c in cases:
        _check_encodable([c.name, c.key, c.output], f"test case {c.name!r}")

    lower = [lower_is_better] if isinstance(lower_is_better, str) else list(lower_is_better)
    upper = [higher_is_better] if isinstance(higher_is_better, str) else list(higher_is_better)
    both = [m for m in lower if m in upper]
    if both:
        raise InvalidInputError(
            f"metric {both[0]!r} is given both --lower-is-better and --higher-is-better"
        )

    metric_names: list[str] = []
    for c in cases:
        for m in c.metrics:
            if m["name"] not in metric_names:
                metric_names.append(m["name"])
    unknown = [(f, m) for f, ms in (("--lower-is-better", lower), ("--higher-is-better", upper))
               for m in ms if m not in metric_names]
    if unknown:
        raise InvalidInputError(
            f"{unknown[0][0]} {unknown[0][1]!r} is not a metric in this run; metrics: "
            + ", ".join(repr(m) for m in metric_names)
        )
    out_names = [_PASS] + [x for m in metric_names for x in (m, m + _PASS_SUFFIX)]
    clash = sorted({n for n in out_names if out_names.count(n) > 1})
    if clash:
        raise InvalidInputError(
            f"DeepEval metric name {clash[0]!r} clashes with another imported metric "
            f"(osel adds 'pass' and '<metric>{_PASS_SUFFIX}'); rename the metric"
        )

    warnings: list[str] = []
    higher: dict[str, bool] = {}
    contradictions: list[str] = []
    for mn in metric_names:
        higher[mn] = mn not in lower
        found = _contradiction(cases, mn, higher[mn])
        if found is None:
            continue
        if mn in lower or mn in upper:
            warnings.append(
                f"metric {found}: DeepEval's verdicts do not follow a plain "
                f"{'higher' if higher[mn] else 'lower'}-is-better threshold; using the direction "
                "you gave"
            )
        else:
            contradictions.append(found)
    if contradictions:
        raise InvalidInputError(
            "DeepEval's own pass/fail verdicts contradict higher-is-better for: "
            + "; ".join(contradictions)
            + ". For each metric, pass --lower-is-better METRIC if a lower score is better (older "
            "DeepEval scored Bias, Toxicity and Hallucination this way), or --higher-is-better "
            "METRIC to state the direction yourself when its pass rule is not a plain threshold"
        )

    by_hash: dict[str, list[str]] = {}
    for c in cases:
        by_hash.setdefault(case_hash(c.key), []).append(c.name)
    n_twins = sum(
        len(names) for names in by_hash.values()
        if len(names) > 1 and any(_DEFAULT_NAME.fullmatch(n) for n in names)
    )
    if n_twins:
        warnings.append(
            f"{n_twins} test cases have the same inputs as another case and are told apart only "
            "by DeepEval's position-based default name; if their order changes between runs their "
            "results can be swapped. Give them distinct names"
        )

    examples: list[dict[str, Any]] = []
    predictions: dict[str, Any] = {}
    seen: set[str] = set()
    for c in cases:
        h = case_hash(c.key)
        ex_id = f"{c.name}-{h[:12]}"
        if ex_id in seen:
            raise InvalidInputError(
                f"test case {c.name!r} appears more than once with the same inputs; osel cannot "
                "tell its copies apart. Give the cases distinct names, or (for repeated runs of the "
                "same cases) save each run separately and use osel compare-repeated"
            )
        seen.add(ex_id)
        scores: dict[str, float | None] = {
            _PASS: None if c.success is None else (1.0 if c.success else 0.0)
        }
        errors: dict[str, str] = {}
        if c.success is None:
            errors[_PASS] = "DeepEval recorded no pass/fail verdict for this test case"
        for m in c.metrics:
            if m["score"] is None:
                reason = m["error"] or "metric errored or did not run"
                scores[m["name"]] = scores[m["name"] + _PASS_SUFFIX] = None
                errors[m["name"]] = errors[m["name"] + _PASS_SUFFIX] = reason
            else:
                scores[m["name"]] = m["score"]
                ok = m["success"]
                scores[m["name"] + _PASS_SUFFIX] = None if ok is None else (1.0 if ok else 0.0)
                if ok is None:
                    errors[m["name"] + _PASS_SUFFIX] = "metric has no threshold verdict"
        examples.append(
            {"id": ex_id, "input": {"name": c.name, "kind": c.kind, "case_sha256": h}}
        )
        predictions[ex_id] = {"scores": scores, "errors": errors, "response": c.output}

    specs: list[str | dict[str, Any]] = [{"use": _METRIC_REF, "params": {"name": _PASS}}]
    for mn in metric_names:
        specs.append({"use": _METRIC_REF, "params": {"name": mn, "higher_is_better": higher[mn]}})
        specs.append({"use": _METRIC_REF, "params": {"name": mn + _PASS_SUFFIX}})
    record = evaluate(examples, metrics=specs, predictions=predictions, name=name or default_name)
    record.config["importer"] = "deepeval"
    record.config["source"] = src_name
    for key, field in (
        ("deepeval_identifier", "identifier"),
        ("deepeval_test_file", "testFile"),
        ("deepeval_dataset_alias", "datasetAlias"),
        ("deepeval_test_run_id", "testRunId"),
    ):
        value = meta.get(field)
        record.config[key] = value if isinstance(value, str) else None
    hyper = meta.get("hyperparameters")
    record.config["deepeval_hyperparameters"] = hyper if isinstance(hyper, dict) else None
    record.config["lower_is_better"] = [m for m in metric_names if not higher[m]]
    if src_name is not None:
        record.dataset["path"] = src_name
    if any(c.has_spans for c in cases):
        warnings.append(
            "some test cases carry traces; span-level (component) metrics are not imported, only "
            "the test-case metrics"
        )
    record.warnings.extend(warnings)
    return record
