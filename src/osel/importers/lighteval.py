"""Import a Hugging Face lighteval per-sample details file as an osel run.

lighteval saves one details file per task with ``--save-details`` (or pushes it to a
``details_<model>`` dataset on the Hub): ``details/<model>/<timestamp>/details_<task>_<timestamp>.parquet``,
written by ``EvaluationTracker.save_details`` in ``src/lighteval/logging/evaluation_tracker.py``.
Each row is one ``DetailsLogger.Detail`` (``src/lighteval/logging/info_loggers.py``). Three row
layouts exist in the wild:

* **lighteval >= 0.11**: three columns, ``doc`` (the ``Doc``: ``query``, ``choices``, ``gold_index``,
  ``instruction``, ``id``, ``task_name``, ``num_samples``, ...), ``model_response`` and ``metric``
  (a mapping from metric name to the per-sample value).
* **lighteval 0.8 to 0.10**: flat, typed columns ``example`` (the query), ``instruction``,
  ``choices``, ``gold``, ``gold_index``, ``predictions``, ..., ``metrics`` (the per-sample mapping)
  and ``specifics``. There is no document ID in this layout.
* **lighteval 0.4 to 0.7** (and 0.3 when typed columns failed): the same flat columns, but every
  cell is ``str(value)``, e.g. ``metrics = "{'acc_norm': 0}"``. osel parses the cells it needs
  (``metrics``, ``choices``, ``gold``, ``gold_index``) with :func:`ast.literal_eval`, never ``eval``,
  after checking the cell is at most ``MAX_CELL_CHARS`` long, and accepts at every level only
  dicts with string keys, lists (tuples become lists), strings, finite numbers, booleans and ``None``.

The file is Parquet. lighteval has no JSON details output, so Parquet support needs ``pyarrow``
(``pip install 'osel[lighteval]'``). A JSON Lines (or JSON array) export of the same rows, for
example ``datasets.Dataset.to_json``, is read with the standard library.

Pairing key. lighteval >= 0.11 sets ``doc.id`` to the document's index in its evaluation split,
before the seeded shuffle and before ``--max-samples`` is applied, so it is stable across runs and
row order does not matter. Each example's ID is that ``doc.id``. For the older layouts, which have
no ID, the example ID is the first 16 hex digits of the content hash below. If doc.ids repeat (a
task evaluated on several splits restarts the index per split) but the content hashes are unique,
those are used instead, with a warning. In every layout the
example's input is a SHA-256 of the document content (``query``/``example``, ``instruction``,
``choices``, ``gold``/``gold_index``) as canonical JSON, so two files whose documents differ (another
task version, prompt function or ``--max-samples``) get different dataset identities and osel
refuses to compare them instead of pairing the wrong rows. The model's prompt, few-shot examples
and responses are not part of the key: they are usually what is being compared.

osel does not re-score anything: each score is lighteval's own per-sample metric value.
"""

from __future__ import annotations

import ast
import hashlib
import importlib
import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from osel import _jsonio
from osel.errors import InvalidInputError, MetricError
from osel.record import RunRecord
from osel.schema import Example

_METRIC_REF = "osel.importers.lighteval:LightevalScore"
_PARQUET_MAGIC = b"PAR1"
_NEW_COLUMNS = ("doc", "metric")
_LEGACY_COLUMNS = ("example", "instruction", "choices", "gold", "gold_index", "metrics")
_STRING_CELL_COLUMNS = ("choices", "gold", "gold_index", "metrics")
# Longest string cell osel will parse. The largest metrics/choices/gold/gold_index cells in real
# string-cell files are tens of characters (OALL v2, 6,000+ rows: 20), and 100,000 characters still
# fits a ~15,000-word reference answer. ast.literal_eval needs about 500 bytes of memory per input
# character on a worst-case cell (a 30 MB cell took ~6 GB), so longer cells are refused unparsed;
# at this limit the worst case is ~0.1 s and ~50 MB.
MAX_CELL_CHARS = 100_000
_LAYOUT_NAMES = {
    "doc": "lighteval>=0.11",
    "flat": "lighteval 0.8-0.10",
    "flat-str": "lighteval 0.3-0.7 (string cells)",
}
_INSTALL_HINT = (
    "reading lighteval Parquet details needs pyarrow: pip install 'osel[lighteval]' "
    "(or export the rows to JSON Lines and import that file)"
)


class LightevalScore:
    """A metric that returns a score computed by lighteval.

    The prediction for each example is a mapping that contains the score under the metric's name.
    """

    version = "lighteval-1"

    def __init__(self, name: str, higher_is_better: bool = True) -> None:
        self.name = name
        self.higher_is_better = bool(higher_is_better)

    def score(self, prediction: Any, example: Example) -> float:
        try:
            return float(prediction["scores"][self.name])
        except (KeyError, TypeError, ValueError) as exc:
            raise MetricError(f"no lighteval score for {self.name!r}: {exc}") from exc


def content_hash(query: Any, instruction: Any, choices: Any, gold: Any, gold_index: Any) -> str:
    """SHA-256 of one document's content as canonical JSON (sorted keys, no whitespace)."""
    payload = {
        "choices": choices,
        "gold": gold,
        "gold_index": gold_index,
        "instruction": instruction or "",
        "query": query,
    }
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _names(value: Any) -> list[str]:
    """A name list; a single string means one name, not its letters."""
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [v for v in value if isinstance(v, str)]


def _read_parquet(path: Path) -> list[dict[str, Any]]:
    try:
        pq = importlib.import_module("pyarrow.parquet")
    except ImportError:
        raise InvalidInputError(f"{path.name}: {_INSTALL_HINT}") from None
    try:
        names = set(pq.read_schema(path).names)
        if all(c in names for c in _NEW_COLUMNS):
            columns = list(_NEW_COLUMNS)
        else:
            columns = [c for c in _LEGACY_COLUMNS if c in names]
        rows: list[dict[str, Any]] = pq.read_table(path, columns=columns).to_pylist()
    except (OSError, ValueError, TypeError) as exc:  # pyarrow's errors derive from these
        raise InvalidInputError(f"cannot read {path} as Parquet: {exc}") from exc
    return rows


def _read_json(path: Path, text: str) -> list[dict[str, Any]]:
    stripped = text.lstrip()
    if stripped.startswith("["):
        try:
            data = _jsonio.loads(text)
        except ValueError as exc:
            raise InvalidInputError(f"{path}: not valid JSON ({exc})") from None
        rows = data
    else:
        rows = []
        for lineno, line in _jsonio.json_lines(text):
            if not line.strip():
                continue
            try:
                rows.append(_jsonio.loads(line))
            except ValueError as exc:
                raise InvalidInputError(
                    f"{path}: line {lineno} is not valid JSON ({exc})"
                ) from None
    for i, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise InvalidInputError(f"{path}: row {i} is not a JSON object")
    return list(rows)


def _read_rows(path: Path, encoding: str) -> list[dict[str, Any]]:
    try:
        with path.open("rb") as fh:
            head = fh.read(4)
    except FileNotFoundError:
        raise InvalidInputError(f"file not found: {path}") from None
    except OSError as exc:
        raise InvalidInputError(f"cannot read {path}: {exc}") from exc
    if head == _PARQUET_MAGIC:
        rows = _read_parquet(path)
    else:
        try:
            text = path.read_text(encoding=encoding)
        except (OSError, UnicodeDecodeError) as exc:
            raise InvalidInputError(f"cannot read {path}: {exc}") from exc
        rows = _read_json(path, text)
    if not rows:
        raise InvalidInputError(f"{path}: no samples found")
    return rows


def _literal(value: Any, column: str, row: int, path: Path) -> Any:
    """Parse one ``str(value)`` cell written by lighteval 0.3-0.7, safely (no ``eval``)."""
    if not isinstance(value, str):
        return value
    where = f"{path.name}: row {row} column {column!r}"
    if len(value) > MAX_CELL_CHARS:
        raise InvalidInputError(
            f"{where} is a {len(value):,}-character string, over osel's limit of "
            f"{MAX_CELL_CHARS:,} characters per cell; real lighteval details cells are far smaller, "
            "so this file is probably not a lighteval details file"
        )
    try:
        parsed = ast.literal_eval(value)
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        raise InvalidInputError(
            f"{where} is the string {value[:80]!r}, which is not a "
            "Python literal osel can read (lighteval 0.3-0.7 store every cell as str(value))"
        ) from None
    return _plain(parsed, where)


def _plain(value: Any, where: str) -> Any:
    """Check a parsed literal at every level; tuples become lists."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        if math.isfinite(value):
            return value
        raise InvalidInputError(f"{where} holds the non-finite number {value!r}")
    if isinstance(value, (list, tuple)):
        return [_plain(v, where) for v in value]
    if isinstance(value, dict):
        bad = [k for k in value if not isinstance(k, str)]
        if bad:
            raise InvalidInputError(f"{where} holds a dict with a non-string key {bad[0]!r}")
        return {k: _plain(v, where) for k, v in value.items()}
    raise InvalidInputError(
        f"{where} holds a {type(value).__name__}; expected only dicts with string keys, lists, "
        "strings, finite numbers, booleans and None"
    )


def _layout(row: dict[str, Any], path: Path) -> str:
    if isinstance(row.get("doc"), dict) and "metric" in row:
        return "doc"
    if "example" in row and "metrics" in row:
        return "flat-str" if isinstance(row.get("metrics"), str) else "flat"
    raise InvalidInputError(
        f"{path.name} is not a lighteval details file: expected columns doc/model_response/metric "
        "(lighteval >= 0.11) or example/.../metrics (older lighteval); use the "
        "details_<task>_<timestamp>.parquet file written by --save-details"
    )


def _score_value(value: Any, metric: str, key: str) -> float:
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError:
            number = math.inf
        if math.isfinite(number):
            return number
    if value is None or isinstance(value, (int, float)):
        raise InvalidInputError(
            f"metric {metric!r} for example {key} is {value!r}, not a finite number"
        )
    raise InvalidInputError(
        f"metric {metric!r} has a non-numeric per-sample value for example {key} "
        f"({type(value).__name__}); it is a corpus-level metric in lighteval (e.g. bleu, chrf, "
        "ter) and has no per-example score osel can compare"
    )


def _task_from_name(path: Path) -> str | None:
    stem = path.stem
    if not stem.startswith("details_"):
        return None
    body = stem[len("details_"):]
    task, sep, _ts = body.rpartition("_")
    return task if sep and task else None


def import_lighteval(
    path: str | Path,
    *,
    metrics: Iterable[str] | None = None,
    name: str | None = None,
    lower_is_better: Iterable[str] = (),
    encoding: str = "utf-8",
) -> RunRecord:
    """Build a run record from a lighteval details file (Parquet, or a JSON Lines export).

    ``metrics``: lighteval metric names to import; may be omitted when the file has exactly one.
    ``lower_is_better``: imported metrics where a lower value is better (default: higher is better).
    The run is not saved.
    """
    from osel.runner import evaluate

    src = Path(path)
    rows = _read_rows(src, encoding)
    layout = _layout(rows[0], src)
    metric_col = "metric" if layout == "doc" else "metrics"
    warnings: list[str] = []

    keyed: list[tuple[str, str, dict[str, Any]]] = []  # (example id, content hash, metric values)
    task_names: set[str] = set()
    max_samples_per_doc = 1
    for i, row in enumerate(rows, start=1):
        if _layout(row, src) != layout:
            raise InvalidInputError(f"{src.name}: row {i} has a different layout from row 1")
        if layout == "flat-str":
            row = {
                k: (_literal(v, k, i, src) if k in _STRING_CELL_COLUMNS else v) for k, v in row.items()
            }
        values = row.get(metric_col)
        if values is None:
            values = {}
        if not isinstance(values, dict):
            raise InvalidInputError(f"{src.name}: row {i} has no per-sample metric mapping")
        if layout == "doc":
            doc = row["doc"]
            doc_id = doc.get("id")
            if isinstance(doc_id, bool) or not isinstance(doc_id, (str, int)) or str(doc_id) == "":
                raise InvalidInputError(
                    f"{src.name}: row {i} has doc.id {doc_id!r}; expected a non-empty ID "
                    "(written by lighteval >= 0.11)"
                )
            digest = content_hash(
                doc.get("query"), doc.get("instruction"), doc.get("choices"), None,
                doc.get("gold_index"),
            )
            key = str(doc_id)
            if isinstance(doc.get("task_name"), str):
                task_names.add(doc["task_name"])
            n = doc.get("num_samples")
            if isinstance(n, int) and not isinstance(n, bool):
                max_samples_per_doc = max(max_samples_per_doc, n)
        else:
            digest = content_hash(
                row.get("example"), row.get("instruction"), row.get("choices"), row.get("gold"),
                row.get("gold_index"),
            )
            key = digest[:16]
        keyed.append((key, digest, values))

    if len(task_names) > 1:
        raise InvalidInputError(
            f"{src.name} mixes several tasks ({', '.join(sorted(task_names))}); "
            "import one task's details file at a time"
        )

    counts = _counts(k for k, _d, _v in keyed)
    dupes = [k for k, n in counts.items() if n > 1]
    if dupes and layout == "doc":
        by_content = _counts(d[:16] for _k, d, _v in keyed)
        if all(n == 1 for n in by_content.values()):
            warnings.append(
                f"doc.id repeats in {src.name} ({len(dupes)} id(s), e.g. {dupes[0]}), probably because "
                "the task evaluates several splits; examples are keyed by a hash of the document "
                "content instead, so this run only compares with runs keyed the same way"
            )
            keyed = [(d[:16], d, v) for _k, d, v in keyed]
            dupes = []
    if dupes:
        what = "doc.id" if layout == "doc" else "document (same query, choices and gold)"
        raise InvalidInputError(
            f"{what} {dupes[0]} appears {counts[dupes[0]]} times in {src.name}; examples cannot be "
            "paired one-to-one (several runs concatenated, or a task evaluated on several splits?)",
            [f"{len(dupes)} duplicated key(s)"],
        )

    available: list[str] = []
    for _key, _digest, values in keyed:
        for m, v in values.items():
            if isinstance(m, str) and m not in available and v is not None:
                available.append(m)
    wanted = list(dict.fromkeys(_names(metrics)))
    if not wanted:
        if len(available) != 1:
            raise InvalidInputError(
                f"{src.name} has metrics {', '.join(available) or '(none)'}; choose with --metric"
            )
        wanted = available
    missing = [m for m in wanted if m not in available]
    if missing:
        raise InvalidInputError(
            f"metric(s) {', '.join(missing)} not in this file; available: {', '.join(available)}"
        )
    lower = _names(lower_is_better)
    stray = [m for m in lower if m not in wanted]
    if stray:
        raise InvalidInputError(
            f"--lower-is-better names metric(s) not being imported: {', '.join(stray)}"
        )

    examples: list[dict[str, Any]] = []
    predictions: dict[str, Any] = {}
    for key, digest, values in keyed:
        examples.append({"id": key, "input": {"content_hash": digest}})
        predictions[key] = {"scores": {m: _score_value(values.get(m), m, key) for m in wanted}}

    specs: list[str | dict[str, Any]] = [
        {"use": _METRIC_REF, "params": {"name": m, "higher_is_better": m not in lower}}
        for m in wanted
    ]
    record = evaluate(examples, metrics=specs, predictions=predictions, name=name or src.stem)
    task = next(iter(task_names), None) or _task_from_name(src)
    record.config["importer"] = "lighteval"
    record.config["source"] = src.name
    record.config["layout"] = _LAYOUT_NAMES[layout]
    if task:
        record.config["task"] = task
    if max_samples_per_doc > 1:
        record.config["num_samples"] = max_samples_per_doc
        record.warnings.append(
            f"lighteval generated up to {max_samples_per_doc} samples per document; each score is "
            "lighteval's per-document aggregate (e.g. pass@k or maj@k), so pairing is per document, "
            "and the two runs should use the same number of samples"
        )
    record.warnings.extend(warnings)
    record.dataset["path"] = src.name
    return record


def _counts(keys: Iterable[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for key in keys:
        counts[key] = counts.get(key, 0) + 1
    return counts
