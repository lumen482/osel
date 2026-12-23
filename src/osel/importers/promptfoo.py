"""Import a promptfoo results file (``promptfoo eval -o results.json``) as osel runs.

The file is promptfoo's ``OutputFile`` (``src/types/index.ts`` in promptfoo/promptfoo):
``{"evalId", "results": EvaluateSummary, "config", "shareableUrl", "metadata": {"promptfooVersion",
...}}``. ``results`` is an ``EvaluateSummaryV3`` (``version: 3``, ``prompts``, ``results``,
``stats``) or the older ``EvaluateSummaryV2`` (``version: 2``, ``table``, ``results``, ``stats``).
Both hold a flat ``results`` list of ``EvaluateResult`` objects, one per test case per column.

A *column* is one (prompt, provider) pair: ``promptIdx`` indexes ``prompts`` (V3) or
``table.head.prompts`` (V2), whose entries carry the prompt ``label`` and the ``provider`` key.
One osel run holds one column.

Pairing key. Each test case becomes one example whose ID is ``"<testIdx>-<h>"``, where ``h`` is the
first 12 hex digits of the SHA-256 of the test's ``vars`` as canonical JSON. ``testIdx`` alone is a
position: if a test is added, removed or reordered, every later index points at a different test
and two runs would be silently mis-paired. A vars hash alone cannot tell apart two tests with the
same vars but different assertions. Together, re-running the same config gives the same IDs, while
a changed test list gives different IDs, so osel refuses the comparison instead of pairing the
wrong rows. The prompt and provider are *not* part of the key: they are usually what is compared.

osel does not re-grade anything. Per example it imports ``pass`` (1 if promptfoo's ``success``,
else 0), ``score`` (the ``gradingResult`` score, or the result's ``score`` when there is no
grading result) and every named assertion metric (``namedScores``).
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from osel import _jsonio
from osel.errors import InvalidInputError, MetricError
from osel.record import RunRecord
from osel.schema import Example

_METRIC_REF = "osel.importers.promptfoo:PromptfooScore"
SUPPORTED_VERSIONS = (2, 3)
_BUILTIN = ("pass", "score")


class PromptfooScore:
    """A metric that returns a score computed by promptfoo.

    The prediction for each example is a mapping that contains the score under the metric's name;
    a missing score (e.g. a named metric whose assertion did not run) is a per-example error.
    """

    version = "promptfoo-1"

    def __init__(self, name: str, higher_is_better: bool = True) -> None:
        self.name = name
        self.higher_is_better = bool(higher_is_better)

    def score(self, prediction: Any, example: Example) -> float:
        try:
            return float(prediction["scores"][self.name])
        except (KeyError, TypeError, ValueError) as exc:
            raise MetricError(f"no promptfoo score for {self.name!r}: {exc}") from exc


def vars_hash(vars_: Any) -> str:
    """SHA-256 of a test's vars as canonical JSON (sorted keys, no whitespace)."""
    text = json.dumps(
        vars_ if vars_ is not None else {},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str,
    )
    return hashlib.sha256(_jsonio.utf8(text, "promptfoo test vars")).hexdigest()


def _read(path: Path, encoding: str) -> dict[str, Any]:
    try:
        text = path.read_text(encoding=encoding)
    except FileNotFoundError:
        raise InvalidInputError(f"file not found: {path}") from None
    except (OSError, UnicodeDecodeError) as exc:
        raise InvalidInputError(f"cannot read {path}: {exc}") from exc
    try:
        data = _jsonio.loads(text)
    except ValueError as exc:
        if not isinstance(exc, json.JSONDecodeError):
            raise InvalidInputError(f"{path}: not valid JSON ({exc})") from None
        hint = (
            " (it looks like JSON Lines; write the file with `promptfoo eval -o results.json`)"
            if exc.msg == "Extra data" else ""
        )
        raise InvalidInputError(f"{path}: not valid JSON ({exc.msg}){hint}") from None
    if not isinstance(data, dict):
        raise InvalidInputError(f"{path}: expected a JSON object (promptfoo's output file)")
    return data


def _summary(data: dict[str, Any], path: Path) -> dict[str, Any]:
    summary = data.get("results")
    if not isinstance(summary, dict) or not isinstance(summary.get("results"), list):
        raise InvalidInputError(
            f"{path}: not a promptfoo results file (no 'results.results' list); "
            "write it with `promptfoo eval -o results.json`"
        )
    version = summary.get("version")
    if isinstance(version, bool) or version not in SUPPORTED_VERSIONS:
        raise InvalidInputError(
            f"{path}: promptfoo results version {version!r} is not supported "
            f"(supported: {', '.join(map(str, SUPPORTED_VERSIONS))})"
        )
    return summary


def _index(value: Any, field: str, pos: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise InvalidInputError(
            f"result {pos} has {field} {value!r}; expected a non-negative integer"
        )
    return value


def _number(value: Any, what: str, where: str) -> float:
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


def _label(obj: Any, *keys: str) -> str | None:
    if isinstance(obj, dict):
        for k in keys:
            v = obj.get(k)
            if isinstance(v, str) and v:
                return v
    return None


class _Column:
    def __init__(self, idx: int) -> None:
        self.idx = idx
        self.prompt: str | None = None
        self.prompt_id: str | None = None
        self.provider: str | None = None
        self.provider_names: set[str] = set()
        self.rows: list[dict[str, Any]] = []

    def describe(self) -> str:
        prompt = self.prompt or "?"
        if len(prompt) > 80:
            prompt = prompt[:80] + "\u2026"
        return (
            f"[{self.idx}] prompt {prompt!r} x provider {self.provider or '?'!r} "
            f"({len(self.rows)} tests)"
        )

    def matches_prompt(self, value: str) -> bool:
        return value in {self.prompt, self.prompt_id}

    def matches_provider(self, value: str) -> bool:
        return value == self.provider or value in self.provider_names


def _columns(summary: dict[str, Any]) -> list[_Column]:
    heads = summary.get("prompts")
    if not isinstance(heads, list):
        table = summary.get("table")
        head = table.get("head") if isinstance(table, dict) else None
        heads = head.get("prompts") if isinstance(head, dict) else None
    heads = heads if isinstance(heads, list) else []

    cols: dict[int, _Column] = {}
    for pos, r in enumerate(summary["results"]):
        if not isinstance(r, dict):
            raise InvalidInputError(f"result {pos} is not an object")
        idx = _index(r.get("promptIdx"), "promptIdx", pos)
        _index(r.get("testIdx"), "testIdx", pos)
        col = cols.get(idx)
        if col is None:
            col = cols[idx] = _Column(idx)
            head = heads[idx] if idx < len(heads) else None
            col.prompt = _label(head, "label", "display", "raw") or _label(
                r.get("prompt"), "label", "display", "raw"
            )
            col.prompt_id = _label(head, "id") or _label(r, "promptId")
            col.provider = _label(head, "provider")
        prov = r.get("provider")
        for name in (_label(prov, "id"), _label(prov, "label")):
            if name:
                col.provider_names.add(name)
        if col.provider is None:
            col.provider = _label(prov, "label", "id")
        col.rows.append(r)
    return [cols[i] for i in sorted(cols)]


def _choose(
    columns: list[_Column], prompt: str | None, provider: str | None, column: int | None,
    src: Path,
) -> _Column:
    listing = "\n  ".join(c.describe() for c in columns)
    picked = columns
    if column is not None:
        if isinstance(column, bool) or not isinstance(column, int):
            raise InvalidInputError(f"column must be an integer, got {column!r}")
        picked = [c for c in picked if c.idx == column]
    if prompt is not None:
        picked = [c for c in picked if c.matches_prompt(prompt)]
    if provider is not None:
        picked = [c for c in picked if c.matches_provider(provider)]
    if len(picked) == 1:
        return picked[0]
    if not picked:
        raise InvalidInputError(
            f"no column in {src.name} matches the selection; columns:\n  {listing}"
        )
    raise InvalidInputError(
        f"{src.name} has {len(picked)} matching (prompt, provider) columns; choose one with "
        f"--prompt/--provider or --column N:\n  {listing}"
    )


def import_promptfoo(
    path: str | Path,
    *,
    prompt: str | None = None,
    provider: str | None = None,
    column: int | None = None,
    name: str | None = None,
    encoding: str = "utf-8",
) -> RunRecord:
    """Build a run record from one column of a promptfoo ``-o results.json`` file (not saved).

    ``prompt``: prompt label (or prompt ID) of the column to import.
    ``provider``: provider ID or label of the column to import.
    ``column``: the column's ``promptIdx``. Any combination may be given; together they must pick
    exactly one column, and may all be omitted when the file has only one.
    """
    from osel.runner import evaluate

    src = Path(path)
    data = _read(src, encoding)
    summary = _summary(data, src)
    columns = _columns(summary)
    if not columns:
        raise InvalidInputError(f"{src}: no results found")
    col = _choose(columns, prompt, provider, column, src)

    # promptfoo >= 0.125.0 marks repetitions with repeatGroupId. Older files record the count
    # only if it was set in the config (evaluateOptions / commandLineOptions); a CLI --repeat
    # is not written to the file, so those runs are caught only by the duplicate-vars warning.
    config = data.get("config")
    repeated = False
    for key in ("evaluateOptions", "commandLineOptions"):
        options = config.get(key) if isinstance(config, dict) else None
        repeat = options.get("repeat") if isinstance(options, dict) else None
        if isinstance(repeat, (int, float)) and not isinstance(repeat, bool) and repeat > 1:
            repeated = True
    if repeated or any(r.get("repeatGroupId") is not None for r in col.rows):
        raise InvalidInputError(
            f"{src.name} was run with --repeat: each test has several results per column, "
            "which are not independent examples. Re-run without --repeat (to compare several "
            "runs per side, use osel compare-repeated)"
        )

    named: list[str] = []
    for r in col.rows:
        found = r.get("namedScores")
        if found is None:
            grading = r.get("gradingResult")
            found = grading.get("namedScores") if isinstance(grading, dict) else None
        if isinstance(found, dict):
            for k in found:
                if isinstance(k, str) and k not in named:
                    named.append(k)
    clash = [k for k in named if k in _BUILTIN]
    if clash:
        raise InvalidInputError(
            f"named metric {clash[0]!r} clashes with osel's built-in promptfoo metric of the "
            "same name; rename the assertion metric in promptfooconfig"
        )

    examples: list[dict[str, Any]] = []
    predictions: dict[str, Any] = {}
    seen: set[str] = set()
    hashes: dict[str, int] = {}
    for r in col.rows:
        test_idx: int = r["testIdx"]
        vars_ = r.get("vars")
        if vars_ is None and isinstance(r.get("testCase"), dict):
            vars_ = r["testCase"].get("vars")
        h = vars_hash(vars_)
        hashes[h] = hashes.get(h, 0) + 1
        ex_id = f"{test_idx}-{h[:12]}"
        where = f"testIdx {test_idx}"
        if ex_id in seen:
            raise InvalidInputError(
                f"{where} appears more than once in column {col.idx}; "
                "is this several evals concatenated?"
            )
        seen.add(ex_id)
        success = r.get("success")
        if not isinstance(success, bool):
            raise InvalidInputError(f"'success' for {where} is {success!r}, not true/false")
        grading = r.get("gradingResult")
        if isinstance(grading, dict) and "score" in grading:
            score = _number(grading.get("score"), "gradingResult score", where)
        else:
            score = _number(r.get("score"), "score", where)
        scores: dict[str, float] = {"pass": 1.0 if success else 0.0, "score": score}
        row_named = r.get("namedScores")
        if row_named is None and isinstance(grading, dict):
            row_named = grading.get("namedScores")
        if isinstance(row_named, dict):
            for k, v in row_named.items():
                if isinstance(k, str):
                    scores[k] = _number(v, f"named metric {k!r}", where)
        examples.append({"id": ex_id, "input": {"test_idx": test_idx, "vars_sha256": h}})
        response = r.get("response")
        predictions[ex_id] = {
            "scores": scores,
            "response": response.get("output") if isinstance(response, dict) else None,
            "error": r.get("error"),
        }

    specs: list[str | dict[str, Any]] = [
        {"use": _METRIC_REF, "params": {"name": m}} for m in (*_BUILTIN, *named)
    ]
    default_name = src.stem if len(columns) == 1 else f"{src.stem}[{col.idx}]"
    record = evaluate(examples, metrics=specs, predictions=predictions, name=name or default_name)
    metadata = data.get("metadata")
    record.config["importer"] = "promptfoo"
    record.config["source"] = src.name
    record.config["promptfoo_version"] = _label(metadata, "promptfooVersion")
    record.config["promptfoo_results_version"] = summary["version"]
    eval_id = data.get("evalId")
    record.config["promptfoo_eval_id"] = eval_id if isinstance(eval_id, str) else None
    record.config["column"] = {"index": col.idx, "prompt": col.prompt, "provider": col.provider}
    record.dataset["path"] = src.name
    n_dup = sum(n for n in hashes.values() if n > 1)
    if n_dup:
        record.warnings.append(
            f"{n_dup} tests in column {col.idx} share their vars with another test; if this file "
            "comes from promptfoo < 0.125 run with --repeat, those are repetitions, not "
            "independent examples (red-team and multi-assertion suites can repeat vars legitimately)"
        )
    return record
