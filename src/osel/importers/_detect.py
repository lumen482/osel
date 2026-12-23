"""Recognise another tool's results file that was given where a run was expected (internal).

Used only after a file failed to load as a run. It looks at the file's structure, imports nothing and
never raises: for a file it cannot say anything about it gives ``None`` and the caller keeps its error.
"""

from __future__ import annotations

import csv
import json
import os
import re
import shlex
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from osel import _jsonio
from osel.errors import InvalidInputError
from osel.importers.scores import (
    check_gzip_text,
    decode,
    file_format,
    leaves,
    read_bytes,
    row_paths,
    separator_advice,
    show_columns,
    wrong_separator,
)

_LABELS = {
    "promptfoo": "a promptfoo results file",
    "lm-eval": "an lm-eval --log_samples file",
    "deepeval": "a DeepEval test run",
    "lighteval": "a lighteval details file",
    "scores": "a file of scores, one row per question",
}
_DOCS = "https://orridian.github.io/osel/docs/compare-scores/"


def _quote(path: str, windows: bool = os.name == "nt") -> str:
    if not windows:
        return shlex.quote(path)
    # Double quotes work in cmd, PowerShell and Git Bash, which drops an unquoted backslash.
    return path if path and all(c.isalnum() or c in "/:._-+" for c in path) else f'"{path}"'


def command(args: list[str]) -> str | None:
    """The shell command, or None if an argument is not safe to paste into every common shell.

    For what the user typed: file names and options. Names read from a file must also pass
    :func:`safe_key`. PowerShell treats curly quotes like straight ones, so outside ASCII only letters,
    digits and combining marks are allowed (and no "modifier letters", some of which look like quotes).
    """
    def safe(c: str) -> bool:
        if c.isascii():
            return c.isprintable() and c not in "$`%\"!"
        return unicodedata.category(c) in ("Ll", "Lu", "Lt", "Lo", "Nd", "Mn", "Mc")

    if not all(safe(c) for arg in args for c in arg):
        return None
    if any(arg.endswith("\\") for arg in args):  # it would escape the closing quote
        return None
    return " ".join(_quote(a) for a in args)


def safe_key(key: str) -> bool:
    """Whether a name read from a file may be part of a printed command."""
    return re.fullmatch(r"[A-Za-z0-9 ._/-]+", key) is not None


def option(flag: str, value: str) -> list[str]:
    return [f"{flag}={value}"] if value.startswith("-") else [flag, value]


KEY_ADVICE = (
    "The key that holds the rows contains a character that a shell may change, so no command is printed. "
    "Give that key to `osel import scores` with --rows, quoted for your shell"
)
NAME_ADVICE = (
    "The path or an option contains a character that a shell may change, such as $, `, % or a curly quote, "
    "so no command is printed. Rename the file if it is the cause"
)


def path_argument(path: str) -> str:
    """The path, spelled so that it cannot be taken for an option."""
    return f"./{path}" if path.startswith("-") else path


def _tool(obj: dict[str, Any]) -> str | None:
    """The tool that writes JSON objects like this one."""
    results = obj.get("results")
    if isinstance(results, dict) and isinstance(results.get("results"), list):
        return "promptfoo"
    if any(k in obj for k in ("testCases", "conversationalTestCases", "testRunData", "testRunLink")):
        return "deepeval"
    if "doc_id" in obj and any(k in obj for k in ("metrics", "resps", "filtered_resps")):
        return "lm-eval"
    if (isinstance(obj.get("doc"), dict) and "metric" in obj) or ("example" in obj and "metrics" in obj):
        return "lighteval"
    return None


@dataclass
class _Found:
    source: str | None  # an `osel import` source; None: not a run, and nothing to import was found
    options: list[str] = field(default_factory=list)
    note: str = ""
    key: str | None = None  # taken from the file and used in the options
    fixes: list[str] = field(default_factory=list)


def _column_options(columns: list[str]) -> tuple[list[str], str]:
    options = [] if "id" in columns else ["--id", "COLUMN"]
    options += [] if "score" in columns else ["--score", "COLUMN"]
    return options, f"\n  Replace COLUMN with one of: {show_columns(columns)}" if options else ""


def _graded(row: dict[str, Any]) -> bool:
    """Whether a JSON row has something like a score, unlike a row of a dataset."""
    values = leaves(row)
    not_scores = ("id", "input", "output", "reference")
    return "score" in values or any(
        isinstance(v, (int, float)) for k, v in values.items() if k not in not_scores
    )


def _json_scores(data: Any, single_row: bool) -> _Found | None:
    if isinstance(data, list):
        if data and all(isinstance(row, dict) for row in data) and _graded(data[0]):
            return _Found("scores", *_column_options(list(leaves(data[0]))))
        return None
    if single_row and len(data) > 1 and _graded(data):
        return _Found("scores", *_column_options(list(leaves(data))))
    # An object with its own id and score is one row, unless it holds the rows too (a summary).
    paths = [p for p in row_paths(data) if _graded(_at(data, p)[0])]
    if len(paths) == 1:
        options, note = _column_options(list(leaves(_at(data, paths[0])[0])))
        return _Found("scores", [*option("--rows", paths[0]), *options], note, key=paths[0])
    if paths:
        return _Found("scores", ["--rows", "KEY"], f"\n  Replace KEY with one of: {show_columns(paths)}")
    if "id" in data and "score" in data and not row_paths(data):
        return _Found("scores")
    return None


def _at(data: dict[str, Any], path: str) -> Any:
    if path in data:
        return data[path]
    value: Any = data
    for key in path.split("."):
        value = value[key]
    return value


def _table_scores(path: Path, text: str) -> _Found | None:
    first = next((line for line in text.split("\n") if line.strip()), "")
    delimiter = "\t" if file_format(path, text) == "TSV" else ","
    fixes = []
    try:
        header = next(csv.reader([first], delimiter=delimiter), [])
        separator = wrong_separator(header, delimiter)
        if separator is not None:
            fixes = [separator_advice(separator)]
            header = next(csv.reader([first], delimiter=separator), [])
    except csv.Error:
        return None
    columns = [c.strip() for c in header]
    by_name = path.name.lower().removesuffix(".gz").endswith((".csv", ".tsv", ".tab"))
    if columns and (by_name or (len(columns) > 1 and {"id", "score"} & set(columns))):
        options, note = _column_options(columns)
        return _Found("scores", options, note, fixes=fixes)
    return None


def _json(path: Path, text: str) -> _Found | None:
    is_document = True
    try:
        data = _jsonio.loads(text)
    except json.JSONDecodeError:
        is_document = False
        data = _jsonio.loads(next(line for line in text.split("\n") if line.strip()))
    if isinstance(data, dict):
        if "run_id" in data:
            return None
        tool = _tool(data)
    else:
        # Of the other tools' importers, only lighteval's reads a JSON array.
        first = data[0] if isinstance(data, list) and data else None
        tool = "lighteval" if isinstance(first, dict) and _tool(first) == "lighteval" else None
    if tool is not None:
        return _Found(tool)
    if not isinstance(data, (dict, list)):
        return None
    found = None
    if is_document or isinstance(data, dict):
        lines = not is_document or file_format(path, text) == "JSON Lines"
        found = _json_scores(data, single_row=lines)
    if found is None and not (isinstance(data, dict) and "schema_version" in data):
        found = _Found(None)
    return found


def _recognise(path: Path) -> _Found | None:
    content, is_gzip = read_bytes(path)
    if content[:4] == b"PAR1":
        found: _Found | None = _Found("lighteval")
        utf16 = False
    else:
        utf16 = content[:2] in (b"\xff\xfe", b"\xfe\xff")
        text = decode(content, "utf-16" if utf16 else "utf-8")
        if is_gzip:
            check_gzip_text(path, text)
        found = _json(path, text) if text.lstrip().startswith(("{", "[")) else _table_scores(path, text)
    if found is not None and found.source is not None:
        if is_gzip and found.source != "scores":
            found.fixes.insert(0, "it is compressed; decompress it")
        if utf16:
            found.fixes.insert(0, "it is a UTF-16 file; save it as UTF-8")
    return found


def import_hint(path: Path) -> str | None:
    """What the file looks like and the command that imports it, or ``None`` to keep the caller's error."""
    try:
        found = _recognise(path)
    except InvalidInputError as exc:  # a damaged or too large gzip file
        return exc.message
    except (OSError, ValueError):
        return None
    if found is None:
        return None
    if found.source is None:
        return (
            f"{path} is not an osel run, and osel found no rows with scores in it. "
            f"To compare your own results, see {_DOCS}"
        )
    problem = f"{path} is not an osel run; it looks like {_LABELS[found.source]}."
    if found.fixes:
        problem += f"\n  First fix the file: {'; '.join(found.fixes)}."
    name = path_argument(str(path))
    # The output keeps the full input name, so two inputs never share an output and none is overwritten.
    line = command(["osel", "import", found.source, name, *found.options, "-o", f"{name}.run.json"])
    if found.key is not None and not safe_key(found.key):
        return f"{problem}\n  {KEY_ADVICE}{found.note}"
    if line is None:
        return f"{problem}\n  {NAME_ADVICE}, then import it with `osel import {found.source}`{found.note}"
    return f"{problem} Import it, then use the new file:\n  {line}{found.note}"
