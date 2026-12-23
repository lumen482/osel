"""Small helpers for reading untrusted JSON / JSON Lines text safely (internal)."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from typing import Any

from osel.errors import InvalidInputError


def json_lines(text: str) -> Iterator[tuple[int, str]]:
    """Yield ``(line_number, line)`` splitting on ``\\n`` only (``\\r\\n`` handled).

    ``str.splitlines`` also splits on U+2028, U+2029, U+0085, ``\\v``, ``\\f`` and ``\\x1c-\\x1e``;
    the first three may appear raw inside JSON strings (e.g. files written with
    ``ensure_ascii=False``), so it would break valid records apart.
    """
    for lineno, line in enumerate(text.split("\n"), start=1):
        yield lineno, line.removesuffix("\r")


def loads(
    text: str, *, object_pairs_hook: Callable[[list[tuple[str, Any]]], Any] | None = None
) -> Any:
    """``json.loads`` that raises only ``json.JSONDecodeError``-like ``ValueError``.

    Huge integers (over the int-string conversion limit) raise a plain ``ValueError`` and very deep
    nesting raises ``RecursionError``; both are turned into ``ValueError`` with a short message.
    """
    try:
        return json.loads(text, object_pairs_hook=object_pairs_hook)
    except json.JSONDecodeError:
        raise
    except RecursionError:
        raise ValueError("JSON is nested too deeply") from None
    except ValueError as exc:
        raise ValueError(f"JSON value cannot be read ({exc})") from None


def error_text(exc: ValueError) -> str:
    """A short message for an exception raised by :func:`loads`."""
    if isinstance(exc, json.JSONDecodeError):
        return f"{exc.msg} (column {exc.colno})"
    return str(exc)


def utf8(text: str, what: str = "input") -> bytes:
    """UTF-8 bytes for hashing; lone surrogates (e.g. ``"\\ud800"`` in JSON) are refused."""
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise InvalidInputError(
            f"{what} contains an unpaired surrogate (U+{ord(exc.object[exc.start]):04X}), "
            "which is not valid Unicode; fix the escape sequence in the file"
        ) from None
