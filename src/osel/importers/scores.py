"""Import a file with one row per question and the score(s) your own script gave it.

Reads CSV, TSV, JSON Lines and JSON, plain or gzip-compressed. The format comes from the file name
(``.csv``, ``.tsv``/``.tab``, ``.jsonl``/``.ndjson``, ``.json``, each with an optional ``.gz``), or from the
content for any other name. A JSON file holds an array of objects, or an object with that array under the
key given as ``rows``.

Column names. In a table a column is a header name. In JSON it is a key, or a dotted path through nested
objects (``metrics.recall``). If any row has a top-level key spelled exactly like the name, dots included,
that key is used in every row; otherwise the name is split at every dot. ``rows`` follows the same rule.

Pairing key. Each row becomes one example whose ID is the text of its id column. With several id columns it
is a JSON object of column names and texts, sorted by name, so naming the columns in another order gives the
same IDs and different columns never match. Rows are never paired by position: a file without the id column is
refused. The dataset identity is built from the set of IDs only, because that is all such a file says about
its questions: files with different IDs are incompatible, but osel cannot see that the same ID stands for a
different question. IDs that are only row numbers (0, 1, 2, ... or 1, 2, 3, ... in the order of the rows
kept) get a warning. Examples are stored in ID order, so the row order of the file has no effect on any
number.

Filter. ``where`` keeps the rows whose column has exactly the given text. JSON ``true``/``false`` have the
text ``true``/``false``, a JSON number its shortest Python form (``3``, ``0.5``), and ``null`` or a missing
key the empty text. A JSON array or object never matches.

osel does not grade anything. A number is taken as it is; ``true``/``false`` and ``pass``/``fail`` become
1/0 only if every non-empty value of the column is one of those words. An empty cell, a JSON ``null`` or
a missing JSON key is an unscored example (a per-example error), never 0.
"""

from __future__ import annotations

import csv
import gzip
import io
import json
import math
import re
import threading
import zlib
from collections import Counter
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from osel import _jsonio
from osel.errors import InvalidInputError, MetricError
from osel.record import RunRecord
from osel.schema import Example

_METRIC_REF = "osel.importers.scores:FileScore"
_WORDS = {"true": 1.0, "false": 0.0, "pass": 1.0, "fail": 0.0}
# ASCII digits only: float() would also accept "1_000" and other scripts' digits.
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_NON_FINITE = re.compile(r"[+-]?(?:nan|inf|infinity)", re.IGNORECASE)
# The variance squares each score; beyond this size that overflows a float.
MAX_ABS_SCORE = 1e100
# csv.field_size_limit is one setting for the whole process, so only one thread may change it at a time.
_FIELD_LIMIT_LOCK = threading.Lock()
# Limits for gzip files only, where a small file can hold a lot. Python objects need far more memory than
# their text, so the number of rows and JSON objects is limited too, before anything is parsed. The densest
# files tried within these limits peaked at 1.6 GB of memory (Python 3.14, Windows); this lowers the harm a
# hostile file can do, it does not make one harmless.
MAX_GZIP_BYTES = 64 * 1024 * 1024
MAX_GZIP_LINES = 500_000  # CSV, TSV and JSON Lines
MAX_GZIP_OBJECTS = 1_000_000  # "{" and "[" characters in JSON and JSON Lines
_LOWER_WORDS = frozenset(
    "latency latencies cost costs error errors loss losses time times token tokens".split()
)
_GZIP_MAGIC = b"\x1f\x8b"
_TSV_SUFFIXES = (".tsv", ".tab")


class FileScore:
    """A metric that returns the score read from the file; an unscored row is a per-example error."""

    version = "scores-1"

    def __init__(self, name: str, higher_is_better: bool = True) -> None:
        self.name = name
        self.higher_is_better = bool(higher_is_better)

    def score(self, prediction: Any, example: Example) -> float:
        value = prediction[self.name]
        if value is None:
            raise MetricError(f"unscored: no value in column {self.name!r}")
        return float(value)


def _repeated(names: Iterable[str]) -> frozenset[str]:
    return frozenset(name for name, n in Counter(names).items() if n > 1)


class _JsonRow(dict[str, Any]):
    """A JSON object that remembers which keys were written more than once."""

    repeated: frozenset[str] = frozenset()


def _json_row(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    plain = dict(pairs)
    if len(plain) == len(pairs):
        return plain
    row = _JsonRow(plain)
    row.repeated = _repeated(k for k, _ in pairs)
    return row


def show(value: Any) -> str:
    """``repr`` cut to a length that fits in an error message."""
    if isinstance(value, (list, dict)):  # repr of a deeply nested value can exhaust the stack
        return f"a JSON {'array' if isinstance(value, list) else 'object'}"
    text = repr(value)
    return text if len(text) <= 80 else text[:80] + "..."


def leaves(row: Mapping[str, Any], depth: int = 4) -> dict[str, Any]:
    """The row's values by column name: its own keys, then nested objects as dotted paths."""
    out: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, dict) and value and depth > 1 and "." not in key:
            nested = leaves(value, depth - 1)
            out.update((f"{key}.{k}", v) for k, v in nested.items() if "." not in k or k not in value)
        else:
            out[key] = value
    return dict(sorted(out.items(), key=lambda item: "." in item[0]))


def row_paths(data: Mapping[str, Any]) -> list[str]:
    """Where a JSON object holds arrays of objects: top-level keys, or else nested dotted paths."""

    def is_rows(value: Any) -> bool:
        return isinstance(value, list) and bool(value) and all(isinstance(v, dict) for v in value)

    top = [k for k, v in data.items() if is_rows(v)]
    return top or [k for k, v in leaves(data).items() if is_rows(v)]


def show_columns(columns: list[str]) -> str:
    shown = ", ".join(show(c) for c in columns[:20])
    return shown + (f" and {len(columns) - 20} more" if len(columns) > 20 else "")


def _plain_name(path: Path) -> Path:
    return path.with_suffix("") if path.suffix.lower() == ".gz" else path


def file_format(path: Path, text: str) -> str:
    """``"JSON"``, ``"JSON Lines"``, ``"TSV"`` or ``"CSV"``, from the file name or else the content.

    ``"JSON"`` may still turn out to be JSON Lines: the two cannot be told apart without parsing.
    """
    suffix = _plain_name(path).suffix.lower()
    if suffix in (".jsonl", ".ndjson"):
        return "JSON Lines"
    if suffix == ".json":
        return "JSON"
    if suffix in _TSV_SUFFIXES:
        return "TSV"
    if suffix == ".csv":
        return "CSV"
    start = text.lstrip()
    if start.startswith(("{", "[")):
        return "JSON"
    return "TSV" if "\t" in start.partition("\n")[0] else "CSV"


def read_bytes(path: Path) -> tuple[bytes, bool]:
    """The file's content, decompressed if it is gzip, and whether it was."""
    try:
        with path.open("rb") as fh:
            if fh.read(2) != _GZIP_MAGIC:
                fh.seek(0)
                return fh.read(), False
            fh.seek(0)
            with gzip.GzipFile(fileobj=fh) as gz:
                data = gz.read(MAX_GZIP_BYTES + 1)
    except FileNotFoundError:
        raise InvalidInputError(f"file not found: {path}") from None
    except (EOFError, zlib.error, gzip.BadGzipFile) as exc:
        raise InvalidInputError(f"{path}: the gzip file is damaged or incomplete ({exc})") from None
    except (OSError, ValueError) as exc:
        raise InvalidInputError(f"cannot read {path}: {exc}") from exc
    if len(data) > MAX_GZIP_BYTES:
        raise InvalidInputError(
            f"{path}: more than {MAX_GZIP_BYTES // (1024 * 1024)} MiB when decompressed, which is osel's "
            "limit for gzip files; decompress it yourself if you trust it"
        )
    return data, True


def decode(data: bytes, encoding: str) -> str:
    """Text with ``\\n`` line ends and no byte-order mark."""
    return io.TextIOWrapper(io.BytesIO(data), encoding=encoding).read().removeprefix("\ufeff")


def check_gzip_text(path: Path, text: str) -> None:
    """Refuse decompressed text that would need far more memory to parse than a file of scores does."""
    fmt = file_format(path, text)
    lines = 0 if fmt == "JSON" else text.count("\n")
    objects = text.count("{") + text.count("[") if fmt.startswith("JSON") else 0
    for count, limit, what in ((lines, MAX_GZIP_LINES, "lines"), (objects, MAX_GZIP_OBJECTS, "JSON objects")):
        if count > limit:
            raise InvalidInputError(
                f"{path}: more than {limit:,} {what}, which is osel's limit for gzip files; decompress it "
                "yourself if you trust it"
            )


def _read_text(path: Path, encoding: str) -> str:
    data, is_gzip = read_bytes(path)
    try:
        text = decode(data, encoding)
        if is_gzip:
            check_gzip_text(path, text)
        return text
    except UnicodeDecodeError as exc:
        raise InvalidInputError(
            f"cannot read {path} as {encoding}: {exc.reason} at byte {exc.start}; save the file as UTF-8"
        ) from None
    except LookupError:
        raise InvalidInputError(f"unknown encoding: {encoding}") from None


def wrong_separator(header: list[str], delimiter: str) -> str | None:
    """The separator a one-column header seems to use instead of ``delimiter``."""
    if len(header) != 1:
        return None
    return next((c for c in (";", "\t", ",") if c != delimiter and c in header[0]), None)


def separator_advice(separator: str) -> str:
    label = "a tab" if separator == "\t" else repr(separator)
    return (
        f"the columns seem to be separated by {label}; save the file with commas as .csv (and decimals "
        "with a point, such as 0.85), or with tabs as .tsv"
    )


class RowsNeededError(InvalidInputError):
    """A JSON object without ``rows``; ``paths`` are the places that hold an array of objects."""

    def __init__(self, message: str, paths: list[str]) -> None:
        super().__init__(message)
        self.paths = paths


# (where the row is, for messages: "line 3" or "row 3"; the row)
_Rows = list[tuple[str, dict[str, Any]]]


def _read_table(path: Path, text: str, delimiter: str) -> tuple[list[str], _Rows]:
    header: list[str] = []
    rows: _Rows = []
    # The default limit (131,072 characters) is smaller than a long model answer.
    with _FIELD_LIMIT_LOCK:
        old_limit = csv.field_size_limit(min(max(len(text), 131_072), 2**31 - 1))
        try:
            # strict: an unclosed quote is an error instead of silently swallowing the rows after it.
            reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
            line = 1
            for fields in reader:
                start, line = line, reader.line_num + 1
                if not fields or (len(fields) == 1 and not fields[0].strip()):
                    continue
                if not header:
                    header = [name.strip() for name in fields]
                    separator = wrong_separator(header, delimiter)
                    if separator is not None:
                        raise InvalidInputError(f"{path}: {separator_advice(separator)}")
                    continue
                if len(fields) != len(header):
                    raise InvalidInputError(
                        f"{path}: line {start} has {len(fields)} field{'s' * (len(fields) != 1)} "
                        f"but the header has {len(header)}; quote any value that contains the separator"
                    )
                rows.append((f"line {start}", dict(zip(header, fields, strict=True))))
        except csv.Error as exc:
            raise InvalidInputError(f"{path}: line {line} is not valid CSV ({exc})") from None
        finally:
            csv.field_size_limit(old_limit)
    return header, rows


def _read_json_lines(path: Path, text: str) -> _Rows:
    rows: _Rows = []
    for lineno, line in _jsonio.json_lines(text):
        if not line.strip():
            continue
        if not rows and line.lstrip().startswith("["):
            raise InvalidInputError(
                f"{path}: line {lineno} starts a JSON array; name the file .json, "
                "or write one object per line"
            )
        try:
            row = _jsonio.loads(line, object_pairs_hook=_json_row)
        except ValueError as exc:
            raise InvalidInputError(
                f"{path}: line {lineno} is not valid JSON ({_jsonio.error_text(exc)}); "
                "expected one JSON object per line"
            ) from None
        if not isinstance(row, dict):
            raise InvalidInputError(f"{path}: line {lineno} is not a JSON object")
        rows.append((f"line {lineno}", row))
    return rows


def _read_json(path: Path, text: str, rows_path: str | None) -> tuple[str, _Rows]:
    """The format found and the rows of a JSON document, or of JSON Lines under another name."""
    if not text.strip():
        return "JSON", []
    try:
        data = _jsonio.loads(text, object_pairs_hook=_json_row)
    except ValueError as exc:
        first = next(line for line in text.split("\n") if line.strip())
        try:
            is_lines = isinstance(_jsonio.loads(first), dict)
        except ValueError:
            is_lines = False
        if is_lines and rows_path is None:
            return "JSON Lines", _read_json_lines(path, text)
        where = f"line {exc.lineno}: " if isinstance(exc, json.JSONDecodeError) else ""
        note = "; --rows needs one JSON object, not JSON Lines" if is_lines else ""
        raise InvalidInputError(
            f"{path}: {where}not valid JSON ({_jsonio.error_text(exc)}){note}"
        ) from None
    if rows_path is not None:
        if not isinstance(data, dict):
            raise InvalidInputError(f"{path}: --rows is only for a JSON object, and this file is not one")
        found = _get(data, rows_path, rows_path in data, str(path))
        paths = row_paths(data)
        if not isinstance(found, list):
            other = f"; arrays of objects are at {show_columns(paths)}" if paths else ""
            raise InvalidInputError(f"{path}: --rows {rows_path!r} is not an array in this file{other}")
        data = found
    elif isinstance(data, dict):
        paths = row_paths(data)
        if not paths:
            return "JSON", [("row 1", data)]
        raise RowsNeededError(
            f"{path}: this is one JSON object, not one row per question; it holds arrays of objects at "
            f"{show_columns(paths)}. Name the one with the rows with --rows",
            paths,
        )
    if not isinstance(data, list):
        raise InvalidInputError(f"{path}: expected a JSON array of objects, one per question")
    rows: _Rows = []
    for i, row in enumerate(data, start=1):
        if not isinstance(row, dict):
            raise InvalidInputError(f"{path}: row {i} is not a JSON object")
        rows.append((f"row {i}", row))
    return "JSON", rows


def _get(row: Mapping[str, Any], column: str, literal: bool, where: str) -> Any:
    """The value of a key or dotted path, or None if it is not there."""
    value: Any = row
    for key in [column] if literal else column.split("."):
        if not isinstance(value, dict) or key not in value:
            return None
        if isinstance(value, _JsonRow) and key in value.repeated:
            raise InvalidInputError(f"{where}: more than one {show(key)} key; rename or remove one")
        value = value[key]
    return value


def _has(row: Mapping[str, Any], column: str) -> bool:
    value: Any = row
    for key in column.split("."):
        if not isinstance(value, dict) or key not in value:
            return False
        value = value[key]
    return True


def _select(path: Path, rows: _Rows, wanted: list[str], header: list[str] | None) -> tuple[_Rows, list[str]]:
    """The rows with only the wanted columns, and which of those the file does not have."""
    literal = {c: header is not None or any(c in row for _, row in rows) for c in wanted}
    if header is not None:
        missing = [c for c in wanted if c not in header]
    else:
        missing = [c for c in wanted if not literal[c] and not any(_has(row, c) for _, row in rows)]
    return [
        (where, {c: _get(row, c, literal[c], f"{path}: {where}") for c in wanted}) for where, row in rows
    ], missing


def _row_id(value: Any, where: str, column: str) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if isinstance(value, str):
        if value.strip():
            return value
    elif value is not None:
        raise InvalidInputError(
            f"{where}: id column {column!r} holds {show(value)}; expected text or a whole number"
        )
    raise InvalidInputError(f"{where}: empty id in column {column!r}; every row needs one")


def _is_empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _word(value: Any) -> float | None:
    if isinstance(value, bool):
        return float(value)
    return _WORDS.get(value.strip().lower()) if isinstance(value, str) else None


def _number(value: Any, where: str) -> float:
    number: float | None = None
    if isinstance(value, (int, float)):
        try:
            number = float(value)
        except OverflowError:
            number = math.inf
    elif isinstance(value, str):
        cell = value.strip()
        if _NUMBER.fullmatch(cell) or _NON_FINITE.fullmatch(cell):
            number = float(cell)
    if number is None:
        raise InvalidInputError(
            f"{where} is {show(value)}, not a number; use numbers such as 1, 0 or 0.75, or only "
            "true/false or pass/fail in the whole column, and leave a cell empty if it was not scored"
        )
    if not math.isfinite(number):
        raise InvalidInputError(
            f"{where} is {show(value)}, not a finite number; leave the cell empty if it was not scored"
        )
    if abs(number) > MAX_ABS_SCORE:
        raise InvalidInputError(f"{where} is {show(value)}, too large to average (limit {MAX_ABS_SCORE:g})")
    return number


def _column(path: Path, rows: _Rows, column: str) -> tuple[list[float | None], bool]:
    """The column's scores (None = unscored) and whether they were true/false or pass/fail."""
    filled = [(line, row[column]) for line, row in rows if not _is_empty(row.get(column))]
    if not filled:
        raise InvalidInputError(f"{path}: column {column!r} has no scores; every cell is empty")
    words = [(line, value) for line, value in filled if _word(value) is not None]
    if words and len(words) != len(filled):
        other_line, other = next((n, v) for n, v in filled if _word(v) is None)
        raise InvalidInputError(
            f"{path}: column {column!r} mixes {show(words[0][1])} ({words[0][0]}) with "
            f"{show(other)} ({other_line}); use only true/false or pass/fail, or only numbers"
        )
    scores: list[float | None] = []
    for line, row in rows:
        value = row.get(column)
        if _is_empty(value):
            scores.append(None)
        elif words:
            scores.append(_word(value))
        else:
            scores.append(_number(value, f"{path}: {line} column {column!r}"))
    return scores, bool(words)


def _column_warnings(column: str, scores: list[float | None], lower_is_better: bool) -> list[str]:
    out = []
    values = [v for v in scores if v is not None]
    if len(values) > 1 and len(set(values)) == 1:
        out.append(f"column {show(column)}: every score is {values[0]:g}; check that it is the right column")
    # "latencyMs" and "total_cost" are read as separate words.
    words = re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", column).lower())
    if not lower_is_better and _LOWER_WORDS & set(words):
        from osel.importers import _detect  # imports this module

        # Printed only when it is safe to paste into a shell.
        option = _detect.option("--lower-is-better", column)
        flag = _detect.command(option) if _detect.safe_key(column) else None
        out.append(
            f"column {show(column)} was imported as higher is better, but its name suggests that lower is "
            f"better; if so, import it again and add {flag or '--lower-is-better with that column name'}"
        )
    return out


def cell_text(value: Any) -> str | None:
    """The text ``where`` compares: see the module docstring. None for a JSON array or object."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)
    return None


def _filter(path: Path, rows: _Rows, where: Mapping[str, str]) -> _Rows:
    kept = rows
    for column, wanted in where.items():
        before, kept = kept, [(n, row) for n, row in kept if cell_text(row[column]) == wanted]
        if not kept:
            values = list(dict.fromkeys(t for _, row in before if (t := cell_text(row[column])) is not None))
            raise InvalidInputError(
                f"{path}: no rows left with {column} = {show(wanted)}; values there: "
                f"{', '.join(show(v) for v in values[:10]) or 'none'}{', ...' if len(values) > 10 else ''}"
            )
    return kept


def _names(value: Iterable[str]) -> list[str]:
    """Distinct names in order; a single string means one name, not its letters."""
    return [value] if isinstance(value, str) else list(dict.fromkeys(value))


def import_scores(
    path: str | Path,
    *,
    id_columns: str | Iterable[str] = "id",
    score_columns: str | Iterable[str] = "score",
    lower_is_better: str | Iterable[str] = (),
    rows: str | None = None,
    where: Mapping[str, Any] | None = None,
    name: str | None = None,
    encoding: str = "utf-8",
) -> RunRecord:
    """Build a run record from a CSV, TSV, JSON Lines or JSON file, one row per question (not saved).

    ``id_columns``: the column(s) that name the question; two files are paired by them, never by row order.
    ``score_columns``: the column(s) to import; each becomes one metric with the column's name.
    ``lower_is_better``: imported columns where a lower value is better (default: higher is better).
    ``rows``: for a JSON object, the key or dotted path of the array that holds the rows.
    ``where``: keep only the rows where every named column has this value, compared as text.

    In JSON a column may be a dotted path such as ``metrics.recall``. What was read and assumed is recorded
    in the run's ``config`` (``source``, ``format``, ``rows_path``, ``rows``, ``rows_dropped``, ``where``,
    ``id_columns``, ``score_columns``).
    """
    from osel.runner import evaluate

    src = Path(path)
    ids = _names(id_columns)
    wanted = _names(score_columns)
    lower = _names(lower_is_better)
    keep: dict[str, str] = {}
    for column, value in (where or {}).items():
        text_value = cell_text(value)
        if text_value is None:
            raise InvalidInputError(f"the value for {column!r} in the row filter must be text or a number")
        keep[column] = text_value
    if not ids or not wanted:
        raise InvalidInputError("give at least one id column and one score column")
    if "" in (*ids, *wanted, *keep):
        raise InvalidInputError(
            "a column with no name cannot be used (it often holds row numbers); name it in the file's header"
        )
    both = [c for c in ids if c in wanted]
    if both:
        raise InvalidInputError(f"column {both[0]!r} cannot be both the id and a score")
    stray = [c for c in lower if c not in wanted]
    if stray:
        raise InvalidInputError(
            f"--lower-is-better names column(s) not being imported: {show_columns(stray)}"
        )

    text = _read_text(src, encoding)
    fmt = file_format(src, text)
    header: list[str] | None = None
    if fmt == "JSON":
        fmt, table = _read_json(src, text, rows)
    elif rows is not None:
        raise InvalidInputError(f"{src}: --rows is only for a .json file that holds one object, not {fmt}")
    elif fmt == "JSON Lines":
        table = _read_json_lines(src, text)
    else:
        header, table = _read_table(src, text, "\t" if fmt == "TSV" else ",")
    del text
    if not table:
        raise InvalidInputError(f"{src}: no rows found; expected one row per question")
    used = list(dict.fromkeys([*ids, *wanted, *keep]))
    selected, missing = _select(src, table, used, header)
    if missing:
        names = header if header is not None else list(dict.fromkeys(k for _, r in table for k in leaves(r)))
        found = f"the columns are {show_columns(names)}" if names else "the rows are empty JSON objects"
        problem = f"{src}: no {show(missing[0])} column; {found}. "
        if missing[0] in ids:
            problem += (
                "Name the column that identifies each question with --id COLUMN. osel does not pair rows "
                "by row order"
            )
        elif missing[0] in wanted:
            problem += "Name the score column with --score COLUMN"
        else:
            problem += "--where needs one of them"
        raise InvalidInputError(problem)
    clash = [c for c in used if c in _repeated(header or [])]
    if clash:
        raise InvalidInputError(f"{src}: more than one {show(clash[0])} column; rename or remove one")
    total = len(selected)
    kept = _filter(src, selected, keep)

    places: dict[str, str] = {}
    for place, row in kept:
        parts = [_row_id(row[c], f"{src}: {place}", c) for c in ids]
        ex_id = parts[0] if len(parts) == 1 else json.dumps(
            dict(zip(ids, parts, strict=True)), ensure_ascii=False, sort_keys=True
        )
        if ex_id in places:
            raise InvalidInputError(
                f"{src}: id {show(ex_id)} appears more than once ({places[ex_id]} and {place}); each "
                "question needs one row. If the file holds several variants, keep one with --where "
                "COLUMN=VALUE. If one column does not identify a "
                "question, repeat --id. If these are repeated runs, average them or keep one run"
            )
        places[ex_id] = place

    read = {c: _column(src, kept, c) for c in wanted}
    predictions = {ex_id: {c: read[c][0][i] for c in wanted} for i, ex_id in enumerate(places)}
    default_name = _plain_name(src).stem
    if keep:
        default_name += f" ({', '.join(f'{c}={v}' for c, v in keep.items())})"
    specs: list[str | dict[str, Any]] = [
        {"use": _METRIC_REF, "params": {"name": c, "higher_is_better": c not in lower}} for c in wanted
    ]
    record = evaluate(
        [{"id": ex_id, "input": ex_id} for ex_id in sorted(places)],
        metrics=specs, predictions=predictions, name=name or default_name, record_predictions=False,
    )
    source = src.name.encode("utf-8", "replace").decode("utf-8")
    record.config["importer"] = "scores"
    record.config["source"] = source
    record.config["format"] = fmt
    record.config["rows_path"] = rows
    record.config["rows"] = len(kept)
    record.config["rows_dropped"] = total - len(kept)
    record.config["where"] = [{"column": c, "value": v} for c, v in keep.items()]
    record.config["id_columns"] = ids
    record.config["score_columns"] = [
        {
            "name": c,
            "higher_is_better": c not in lower,
            "scored": sum(v is not None for v in read[c][0]),
            "unscored": sum(v is None for v in read[c][0]),
            "words_read_as_1_0": read[c][1],
        }
        for c in wanted
    ]
    record.dataset["path"] = source
    record.warnings[:0] = [w for c in wanted for w in _column_warnings(c, read[c][0], c in lower)]
    order = list(places)
    if len(order) > 1 and any(order == [str(i) for i in range(k, k + len(order))] for k in (0, 1)):
        record.warnings.insert(
            0,
            "the ids are just row numbers, so a comparison is only valid if both files list the same "
            "questions in the same order",
        )
    return record


def summary(record: RunRecord) -> dict[str, Any]:
    """What :func:`import_scores` read and assumed, for display."""
    keys = (
        "source", "format", "rows_path", "rows", "rows_dropped", "where", "id_columns", "score_columns",
    )
    return {k: record.config[k] for k in keys}


def render_filter(record: RunRecord) -> str | None:
    """The row filter as one line, or None if there was none."""
    s = record.config
    if not s.get("where"):
        return None
    rule = " and ".join(f"{w['column']} = {w['value']!r}" for w in s["where"])
    return f"filter {rule}: {s['rows']} row{'s' * (s['rows'] != 1)} kept, {s['rows_dropped']} dropped"


def render_summary(record: RunRecord) -> str:
    s = summary(record)
    ids = s["id_columns"]
    under = f" under {s['rows_path']!r}" if s["rows_path"] is not None else ""
    out = [
        f"Read {s['source']} as {s['format']}: {s['rows']} row{'s' * (s['rows'] != 1)}{under}, one per "
        f"question, ids from column{'s' * (len(ids) != 1)} {' + '.join(repr(c) for c in ids)}"
    ]
    kept = render_filter(record)
    if kept is not None:
        out.append(f"  {kept}")
    for c in s["score_columns"]:
        out.append(
            f"  {c['name']!r}: {c['scored']} scored, {c['unscored']} unscored; "
            f"{'higher' if c['higher_is_better'] else 'lower'} is better"
            + ("; true/false or pass/fail read as 1/0" if c["words_read_as_1_0"] else "")
        )
    return "\n".join(out)
