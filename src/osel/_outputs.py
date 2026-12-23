"""Guard for commands that write to a path the user chose."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from osel.errors import InvalidInputError


def refuse_input_overwrite(
    output: str | Path, inputs: Iterable[str | Path | None], *, flag: str = "--output"
) -> None:
    """Raise ``InvalidInputError`` if writing ``output`` would replace one of ``inputs``.

    Files are compared by identity (``samefile``), so another spelling of the path, a different case
    on Windows or macOS, a symbolic link and a hard link all count. An unrelated existing file is
    fine. ``None`` and missing inputs are ignored: reading them reports the better error.
    """
    out = Path(output)
    if not out.exists():
        return
    for item in inputs:
        if item is not None and Path(item).exists() and out.samefile(item):
            raise InvalidInputError(
                f"refusing to write {flag} {out}: it is an input of this command ({item}); "
                "choose another file name"
            )
