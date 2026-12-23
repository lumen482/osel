"""Produce real output files from the latest upstream tools, for the upstream compatibility tests.

Usage::

    python tests/compat/generate.py promptfoo --out compat-out
    python tests/compat/generate.py lm-eval --out compat-out --python /path/to/isolated/venv/python

Each generator runs the upstream tool twice on a tiny, fixed suite (a baseline run and a run with a
deliberate, known change), fully offline: promptfoo uses its ``echo`` provider and lm-eval uses a
scripted model (``lm_eval/run_lm_eval.py``) on a local JSONL task. No API keys, no model downloads,
no model calls. The tool itself is installed from its package registry by the caller.

Output: ``<out>/<tool>/`` holds the two files and ``meta.json``, which records the upstream version
and what the test suite must find (see ``test_upstream_compat.py``).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess  # noqa: S404 - runs fixed upstream commands, no user input
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The deliberate change, shared by both tools' suites: 10 cases, the baseline passes cases 0-7, the
# current run passes 0-4, 8 and 9 (loses 5, 6, 7; gains 8, 9).
EXPECTED = {
    "n": 10,
    "baseline_pass": 8,
    "current_pass": 7,
    "lost": 3,  # baseline right, current wrong
    "gained": 2,  # baseline wrong, current right
}


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None, ok: tuple[int, ...] = (0,)) -> str:
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.run(  # noqa: S603 - fixed argument lists
        cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if proc.returncode not in ok:
        sys.stderr.write(proc.stdout[-4000:] + "\n" + proc.stderr[-8000:] + "\n")
        raise SystemExit(f"command failed with exit code {proc.returncode}: {' '.join(cmd)}")
    return proc.stdout


def gen_promptfoo(out: Path, spec: str) -> dict[str, object]:
    npx = shutil.which("npx")
    if npx is None:
        raise SystemExit("npx not found: install Node.js to run the promptfoo generator")
    work = out / "promptfoo"
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(
        PROMPTFOO_DISABLE_TELEMETRY="1",
        PROMPTFOO_DISABLE_UPDATE="1",
        PROMPTFOO_DISABLE_SHARING="1",
        # Keep promptfoo's local database and cache inside the output directory.
        PROMPTFOO_CONFIG_DIR=str((work / ".promptfoo").resolve()),
        PROMPTFOO_CACHE_PATH=str((work / ".promptfoo" / "cache").resolve()),
    )
    pkg = f"promptfoo@{spec}"
    version = _run([npx, "--yes", pkg, "--version"], HERE, env).strip().splitlines()[-1].strip()
    files = {}
    for name in ("baseline", "current"):
        dest = (work / f"{name}.json").resolve()
        # promptfoo exits 100 when some tests fail, which the suite does on purpose.
        _run(
            [npx, "--yes", pkg, "eval", "-c", f"{name}.yaml", "-o", str(dest),
             "--no-cache", "--no-table", "--no-progress-bar", "--no-write"],
            HERE / "promptfoo", env, ok=(0, 100),
        )
        files[name] = dest.name
    return {"tool": "promptfoo", "version": version, **files}


def gen_lm_eval(out: Path, python: str) -> dict[str, object]:
    work = (out / "lm-eval").resolve()
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update(
        HF_DATASETS_OFFLINE="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
        PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
    )
    version = _run(
        [python, "-c", "import importlib.metadata as m; print(m.version('lm_eval'))"], HERE, env
    ).strip()
    files: dict[str, object] = {}
    for name in ("baseline", "current"):
        _run([python, str(HERE / "lm_eval" / "run_lm_eval.py"), name, str(work / name)], HERE, env)
        samples = sorted((work / name).rglob("samples_osel_compat_*.jsonl"))
        results = sorted((work / name).rglob("results_*.json"))
        if len(samples) != 1 or len(results) != 1:
            raise SystemExit(f"expected one samples and one results file under {work / name}, got "
                             f"{[str(p) for p in samples + results]}")
        files[name] = samples[0].relative_to(work).as_posix()
        files[f"{name}_results"] = results[0].relative_to(work).as_posix()
    return {"tool": "lm-eval", "version": version, **files}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tool", choices=["promptfoo", "lm-eval"])
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--spec", default="latest", help="promptfoo npm version or tag (default: latest)")
    ap.add_argument("--python", default=sys.executable, help="python of the env with lm-eval installed")
    args = ap.parse_args(argv)
    out = Path(args.out)
    meta = gen_promptfoo(out, args.spec) if args.tool == "promptfoo" else gen_lm_eval(out, args.python)
    meta["expected"] = EXPECTED
    (out / str(meta["tool"]) / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
