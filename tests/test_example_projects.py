"""The three example projects: run every README command and compare it with the output shown there."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
GATE = "pytest-regression-gate"
PROJECTS = [GATE, "choose-a-judge", "plan-before-spending"]
# Commands that are documented to end with another exit code than 0.
EXIT_CODES = {"python -m pytest -q --app-version v3": 1}
V2_RESULT = "0.8000    0.7750   -0.0250"
NOT_RUN = "The regression gate did not run"


def _copy(project: str, tmp_path: Path) -> Path:
    # Outside the repository, so nothing can depend on files next to the folder.
    return Path(shutil.copytree(
        EXAMPLES / project, tmp_path / project,
        ignore=shutil.ignore_patterns(".venv", ".osel", "runs", "plan.json", "__pycache__", ".pytest_cache"),
    ))


def _run(command: str, cwd: Path, expected: int = 0) -> str:
    program, *args = shlex.split(command, comments=True)
    argv = {"python": [sys.executable], "osel": [sys.executable, "-m", "osel"]}[program] + args
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "COV_"))}
    env.update(PYTHONPATH=str(ROOT / "src"), PYTHONIOENCODING="utf-8", COLUMNS="80")
    done = subprocess.run(
        argv, cwd=cwd, env=env, capture_output=True, encoding="utf-8", timeout=120, check=False
    )
    assert done.returncode == expected, (command, done.returncode, done.stdout, done.stderr)
    return done.stdout


def _normalize(text: str) -> str:
    text = re.sub(r"\b\d{8}T\d{6}Z-[0-9a-f]{8}\b", "RUN_ID", text)
    text = re.sub(r"\b(passed|deselected) in \d+\.\d+s", r"\1 in TIME", text)
    # pytest pads its headings to the terminal width.
    lines = text.strip("\n").splitlines()
    return "\n".join(re.sub(r"^([=_])\1+ (.*) \1+$", r"\1 \2 \1", line) for line in lines)


def _assert_shown(shown: str, real: str, command: str) -> None:
    """Every part of the shown block (split at `...` lines) must appear in the output, in order."""
    real, position = "\n" + _normalize(real) + "\n", 0
    for part in re.split(r"^\.\.\.$", shown, flags=re.MULTILINE):
        wanted = "\n" + _normalize(part) + "\n"
        found = real.find(wanted, position)
        assert found >= 0, f"README output for `{command}` is out of date.\nShown:{wanted}\nReal:{real}"
        position = found + len(wanted) - 1


@dataclass
class Walk:
    """One pass through a project: its own tests, then every README command, in a single copy."""

    cwd: Path
    own_tests: str
    outputs: dict[str, str] = field(default_factory=dict)
    files: dict[str, dict[str, Any]] = field(default_factory=dict)

    def snapshot(self, path: str) -> dict[str, Any]:
        return json.loads((self.cwd / path).read_text(encoding="utf-8"))


def _blocks(project: str) -> list[tuple[str, str]]:
    readme = (EXAMPLES / project / "README.md").read_text(encoding="utf-8")
    return re.findall(r"^```(\w*)\n(.*?)^```$", readme, re.MULTILINE | re.DOTALL)


def _commands(body: str) -> list[str]:
    return [] if "pip install" in body else body.strip().splitlines()


@pytest.fixture(scope="module")
def walks(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Walk]:
    def walk(project: str) -> Walk:
        cwd = _copy(project, tmp_path_factory.mktemp("walk"))
        result = Walk(cwd, _run("python -m pytest -q", cwd))
        if project == GATE:  # what the run without options tested, before the README commands change it
            result.files["default run"] = result.snapshot("runs/current.json")
            power = "osel power --from-runs baseline.json runs/current.json"
            result.outputs[power] = _run(power, cwd)
        for language, body in _blocks(project):
            for command in _commands(body) if language == "bash" else []:
                result.outputs[command] = _run(command, cwd, EXIT_CODES.get(command, 0))
        return result

    with ThreadPoolExecutor() as pool:
        return dict(zip(PROJECTS, pool.map(walk, PROJECTS), strict=True))


@pytest.mark.parametrize("project", PROJECTS)
def test_readme_commands_and_outputs(project: str, walks: dict[str, Walk]) -> None:
    checked, command = 0, ""
    for language, body in _blocks(project):
        if language == "bash":
            assert _commands(body) or "-r requirements.txt" in body
            command = (_commands(body) or [""])[-1]
            continue
        assert language == "text" and command, f"unexpected {language!r} block"
        output = walks[project].outputs[command]
        _assert_shown(body, output, command)
        if command.startswith(("osel", "python plan", "python decide", "python compare")):
            assert _normalize(body) == _normalize(output), f"only part of `{command}` is shown"
        checked += 1
    assert checked == {GATE: 3, "choose-a-judge": 5, "plan-before-spending": 6}[project]


@pytest.mark.parametrize("project", PROJECTS)
def test_own_tests_pass(project: str, walks: dict[str, Walk]) -> None:
    assert " passed" in walks[project].own_tests


def test_gate_readme_power_claim(walks: dict[str, Walk]) -> None:
    # The default run is v2 against the v1 baseline, as after step 2.
    power = walks[GATE].outputs["osel power --from-runs baseline.json runs/current.json"]
    assert "a gap of 8.5 points or more with 80% power" in power
    assert "8.5 points" in (EXAMPLES / GATE / "README.md").read_text(encoding="utf-8")


def test_default_run_tests_the_new_version_not_the_baseline(walks: dict[str, Walk]) -> None:
    workflow = (EXAMPLES / GATE / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    assert "- run: python -m pytest -q\n" in workflow
    committed = json.loads((EXAMPLES / GATE / "baseline.json").read_text(encoding="utf-8"))
    assert (committed["name"], walks[GATE].files["default run"]["name"]) == ("v1", "v2")
    assert V2_RESULT in walks[GATE].own_tests and NOT_RUN not in walks[GATE].own_tests


def test_committed_baseline_holds_the_v1_scores(walks: dict[str, Walk]) -> None:
    committed = json.loads((EXAMPLES / GATE / "baseline.json").read_text(encoding="utf-8"))
    fresh = walks[GATE].snapshot("baseline.json")  # recorded by README step 1
    assert fresh["run_id"] != committed["run_id"]
    for key in ("dataset", "metrics", "aggregates", "examples"):
        assert committed[key] == fresh[key], key


def _replace(path: Path, old: str, new: str) -> None:
    source = path.read_text(encoding="utf-8")
    assert old in source, f"{old!r} is not in {path}"
    path.write_text(source.replace(old, new), encoding="utf-8")


SCORE_LINE = 'scores[case["id"]] = 1 if right else 0'
SECOND_TEST = SCORE_LINE + """


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["id"])
def test_tone(case, app_version, scores):
    scores[case["id"]] = 1 if support_bot.answer(case, app_version).startswith("It is") else 0
"""
BROKEN_SCORES = {  # new code: what the refused recording says
    'scores[case["id"].upper()] = 1 if right else 0': "unknown case ids",
    'scores[case["id"]] = "pass" if right else "fail"': "baseline not saved: 120 of 120 cases",
    'scores[case["id"]] = float("nan") if int(case["id"][-3:]) % 2 else 1': "baseline not saved: 60 of 120",
    'scores[case["id"]] = 0': "baseline not saved: every score is 0",
    SECOND_TEST: "already has a score from tests/test_support_bot.py::test_answer[case-001]",
    # Even if the second test hides its error, the gate fails.
    SECOND_TEST.replace("\n@pytest", "\n@pytest.mark.xfail\n@pytest"): "already has a score from",
}


def test_gate_refuses_to_record_a_bad_baseline(tmp_path: Path) -> None:
    before = (EXAMPLES / GATE / "baseline.json").read_bytes()

    def record_then_run(number: int, code: str) -> tuple[str, bytes]:
        cwd = _copy(GATE, tmp_path / str(number))
        _replace(cwd / "tests" / "test_support_bot.py", SCORE_LINE, code)
        out = _run("python -m pytest -q --app-version v1 --record-baseline", cwd, expected=1)
        after = (cwd / "baseline.json").read_bytes()
        _run("python -m pytest -q --app-version v3", cwd, expected=1)
        return out, after

    with ThreadPoolExecutor() as pool:
        results = list(pool.map(record_then_run, range(len(BROKEN_SCORES)), BROKEN_SCORES))
    for (code, message), (out, after) in zip(BROKEN_SCORES.items(), results, strict=True):
        assert message in out, code
        assert "FAILED tests/test_no_real_regression.py" in out, code
        assert after == before, code


def test_gate_fails_on_a_bad_baseline_that_was_already_committed(tmp_path: Path) -> None:
    cwd = _copy(GATE, tmp_path)
    path = cwd / "baseline.json"
    baseline = json.loads(path.read_text(encoding="utf-8"))
    for example in baseline["examples"]:
        example["scores"] = {}
    baseline["aggregates"]["score"].update(n=0, n_errors=120, mean=None)
    path.write_text(json.dumps(baseline), encoding="utf-8")
    commands = [f"python -m pytest -q --app-version {version}" for version in ("v1", "v3")]
    with ThreadPoolExecutor() as pool:
        for out in pool.map(lambda command: _run(command, cwd, expected=1), commands):
            assert "In the baseline, 120 of 120 cases have no finite numeric score" in out


def test_gate_says_when_it_did_not_run(tmp_path: Path) -> None:
    cwd = _copy(GATE, tmp_path)
    # A plugin with xdist's name is enough to see the message; xdist itself is not a dev dependency.
    (cwd / "fake_xdist.py").write_text(
        "def pytest_configure(config):\n    config.pluginmanager.register(object(), 'dsession')\n",
        encoding="utf-8",
    )
    commands = {
        "python -m pytest -q -k test_answer": 0,
        "python -m pytest -q tests/test_regression_gate.py": 0,
        "python -m pytest -q -k test_no_real_regression": 1,
        "python -m pytest -q -p fake_xdist tests/test_regression_gate.py": 0,
    }
    with ThreadPoolExecutor() as pool:
        some, one_file, alone, xdist = pool.map(lambda c: _run(c, cwd, commands[c]), commands)
    assert NOT_RUN in some and NOT_RUN in one_file
    assert "no test recorded a score" in alone and NOT_RUN not in alone
    assert "Running under pytest-xdist: the gate's report is not shown here." in xdist
    assert NOT_RUN not in xdist


def test_gate_readme_steps_work_for_another_app(tmp_path: Path) -> None:
    """Follow "Use it with your own tests" with an app called myapp, a package `tests` and pyproject.toml."""
    source, cwd = EXAMPLES / GATE, tmp_path / "other"
    (cwd / "tests").mkdir(parents=True)
    copied = ["regression_gate.py", "conftest.py", "tests/test_no_real_regression.py"]
    readme = (source / "README.md").read_text(encoding="utf-8")
    for name in copied:
        assert f"`{name}`" in readme
        shutil.copy(source / name, cwd / name)
    (cwd / "tests" / "__init__.py").touch()
    (cwd / "pyproject.toml").write_text('[tool.pytest.ini_options]\npythonpath = ["."]\n', encoding="utf-8")
    cases = [{"id": f"q{i}", "question": f"{i} + 1?", "expected": str(i + 1)} for i in range(40)]
    (cwd / "cases.jsonl").write_text("".join(json.dumps(c) + "\n" for c in cases), encoding="utf-8")
    (cwd / "myapp.py").write_text("def ask(i):\n    return str(i + 1)\n", encoding="utf-8")
    # Also the second option for several scores: a gate of its own.
    _replace(cwd / "conftest.py", "@pytest.fixture\ndef show_report",
             '@pytest.fixture(scope="session")\ndef tone_scores():\n    return Scores()\n\n\n'
             "@pytest.fixture\ndef show_report")
    tone = cwd / "tests" / "test_no_real_regression_tone.py"
    shutil.copy(cwd / "tests" / "test_no_real_regression.py", tone)
    text = re.sub(r"\bscores\b", "tone_scores", tone.read_text(encoding="utf-8"))
    text = text.replace("def test_no_real_regression", "def test_no_real_regression_tone")
    text = text.replace('"baseline.json"', '"baseline_tone.json"')
    text = text.replace('"current.json"', '"current_tone.json"')
    tone.write_text(text, encoding="utf-8")
    (cwd / "tests" / "test_myapp.py").write_text(
        "import myapp\nimport pytest\nfrom regression_gate import load_cases\n\n\n"
        '@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["id"])\n'
        "def test_ask(case, scores, tone_scores):\n"
        '    reply = myapp.ask(int(case["id"][1:]))\n'
        '    scores[case["id"]] = 1 if reply == case["expected"] else 0\n'
        '    tone_scores[case["id"]] = 1 if "sorry" not in reply else 0\n',
        encoding="utf-8",
    )
    recorded = _run("python -m pytest -q --record-baseline", cwd)
    assert "in baseline.json, average 1.0000" in recorded
    assert "in baseline_tone.json, average 1.0000" in recorded
    (cwd / "myapp.py").write_text(
        "def ask(i):\n    return str(i + 1) if i > 15 else 'about ' + str(i + 1)\n",
        encoding="utf-8",
    )
    out = _run("python -m pytest -q", cwd, expected=1)
    assert "FAILED tests/test_no_real_regression.py::" in out and "1 failed, 41 passed" in out
    assert "UNCHANGED" in out and "DEGRADED" in out


@pytest.mark.parametrize("project", PROJECTS)
def test_synthetic_data_is_labelled(project: str) -> None:
    folder = EXAMPLES / project
    assert "**The data is synthetic.**" in (folder / "README.md").read_text(encoding="utf-8")
    files = [p for p in folder.rglob("*.jsonl") if ".osel" not in p.parts]
    assert files
    for path in files:
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            assert row.get("synthetic") is True or row["metadata"]["synthetic"] is True, path


def test_docs_page_lists_every_project() -> None:
    page = (ROOT / "docs" / "example-projects.md").read_text(encoding="utf-8")
    assert all(f"/tree/main/examples/{project})" in page for project in PROJECTS)
