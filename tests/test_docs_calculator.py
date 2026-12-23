"""docs/calculator.md: the browser calculator must give the same numbers as vendor/osel_paired.py.

The numeric tests run docs/javascripts/paired-calculator.js in Node and are skipped when Node is not
installed, except in CI (the CI environment variable is set), where they fail instead. The static
checks on the page and script always run.
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "docs" / "javascripts" / "paired-calculator.js"
PAGE = ROOT / "docs" / "calculator.md"
NODE = shutil.which("node")


def _may_skip(node: str | None, ci: str | None) -> bool:
    """Without Node, skip on a contributor's machine but let the tests fail in CI."""
    return node is None and not ci


needs_node = pytest.mark.skipif(_may_skip(NODE, os.environ.get("CI")), reason="Node is not installed")

Table = tuple[int, int, int, int]  # both, only A, only B, neither

# Calls api[name](...args) for each request; an exception is returned as {"error": message}.
RUNNER = """
const api = require(process.argv[1]);
const calls = JSON.parse(require("fs").readFileSync(0, "utf8"));
const num = (k, v) => (v === Infinity ? "inf" : v);
process.stdout.write(JSON.stringify(calls.map(([name, args]) => {
  try { return { ok: api[name](...args) }; } catch (e) { return { error: e.message }; }
}), num));
"""


# Runs the script as the page does, against a minimal stand-in for the four-count form. Each step is
# {values, event}; the text of the error and result regions is recorded after each one.
DOM_RUNNER = """
const fs = require("fs");
class El {
  constructor() { this.kids = []; this.text = ""; this.attrs = {}; this.on = {}; this.value = ""; }
  set textContent(v) { this.text = String(v); this.kids = []; }
  get textContent() { return this.text + this.kids.map((k) => k.textContent).join("|"); }
  appendChild(k) { this.kids.push(k); }
  replaceChildren(...kids) { this.text = ""; this.kids = kids; }
  setAttribute(k, v) { this.attrs[k] = v; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(name, f) { this.on[name] = f; }
  focus() {}
}
const form = new El(), error = new El(), result = new El(), button = new El();
const fields = [new El(), new El(), new El(), new El()];
button.disabled = true;
form.querySelectorAll = () => fields;
form.querySelector = () => button;
const byId = { "osel-counts": form, "osel-counts-error": error, "osel-counts-result": result };
const document = { getElementById: (id) => byId[id] || null, createElement: () => new El() };
require("vm").runInNewContext(fs.readFileSync(process.argv[1], "utf8"), { document });
const steps = JSON.parse(fs.readFileSync(0, "utf8"));
process.stdout.write(JSON.stringify(steps.map(({ values, event }) => {
  values.forEach((v, i) => { fields[i].value = v; });
  form.on[event]({ preventDefault() {} });
  return {
    error: error.textContent, result: result.textContent, enabled: !button.disabled,
    invalid: fields.map((f) => f.attrs["aria-invalid"] === "true"),
  };
})));
"""


def _load_vendor() -> ModuleType:
    spec = importlib.util.spec_from_file_location("osel_paired", ROOT / "vendor" / "osel_paired.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["osel_paired"] = mod  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(mod)
    return mod


vp = _load_vendor()


def _node(program: str, data: Any) -> Any:
    assert NODE is not None, "Node is required to run these tests in CI"
    done = subprocess.run(
        [NODE, "-e", program, str(SCRIPT)],
        input=json.dumps(data),
        capture_output=True,
        encoding="utf-8",
        timeout=300,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _js(calls: list[tuple[str, list[Any]]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = _node(RUNNER, calls)
    return out


def _ok(name: str, *args: Any) -> Any:
    result = _js([(name, list(args))])[0]
    assert "error" not in result, result
    return result["ok"]


def _tables() -> list[Table]:
    """Every table with up to 12 items, edge cases at many sizes, and seeded random tables."""
    out: list[Table] = [
        (w, x, y, n - w - x - y)
        for n in range(1, 13)
        for w in range(n + 1)
        for x in range(n - w + 1)
        for y in range(n - w - x + 1)
    ]
    for n in (13, 30, 100, 164, 500, 1000, 1074, 1075, 1076, 2000, 5000, 14042, 100000, 1000000):
        out += [(n, 0, 0, 0), (0, 0, 0, n), (n // 2, 0, 0, n - n // 2)]  # no discordant pairs
        for d in (1, 5, 6, 12):
            out += [(n - d, d, 0, 0), (n - d, 0, d, 0), (0, d, 0, n - d), (0, 0, d, n - d)]
        if n <= 5000:  # every item discordant: one-sided, even, and in between
            out += [(0, n, 0, 0), (0, 0, n, 0), (0, n // 2, n - n // 2, 0), (0, n // 3, n - n // 3, 0)]
    rng = random.Random(35)
    for _ in range(3000):
        n = rng.choice([13, 20, 50, 164, 500, rng.randint(13, 3000)])
        cuts = sorted(rng.randint(0, n) for _ in range(3))
        cells = [cuts[0], cuts[1] - cuts[0], cuts[2] - cuts[1], n - cuts[2]]
        rng.shuffle(cells)
        out.append((cells[0], cells[1], cells[2], cells[3]))
    for _ in range(60):  # large benchmarks with realistic disagreement
        n = rng.randint(3000, 20000)
        x, y = rng.randint(0, n // 10), rng.randint(0, n // 10)
        w = rng.randint(0, n - x - y)
        out.append((w, x, y, n - w - x - y))
    return out


@needs_node
def test_matches_vendored_python() -> None:
    tables = _tables()
    results = _js([("compare", list(t)) for t in tables])
    worst_abs = worst_rel_p = 0.0
    for (w, x, y, z), result in zip(tables, results, strict=True):
        got, n = result["ok"], w + x + y + z
        low, high = vp.newcombe_paired_interval(w, x, y, z)
        assert (got["n"], got["onlyA"], got["onlyB"]) == (n, x, y)
        for key, want in (
            ("rateA", (w + x) / n),
            ("rateB", (w + y) / n),
            ("diff", (y - x) / n),
            ("low", low),
            ("high", high),
        ):
            worst_abs = max(worst_abs, abs(got[key] - want))
        assert (got["low"] > 0 or got["high"] < 0) == (low > 0 or high < 0), (w, x, y, z)
        p = vp.mcnemar_exact(x, y)
        assert (got["p"] < 0.05) == (p < 0.05), (w, x, y, z)
        if p > 1e-290:
            worst_rel_p = max(worst_rel_p, abs(got["p"] - p) / p)
        else:  # at the edge of double precision both must be vanishingly small
            assert 0 <= got["p"] < 1e-280
    print(f"{len(tables)} tables: max abs {worst_abs:.3g}, max relative p {worst_rel_p:.3g}")
    assert worst_abs < 1e-12
    assert worst_rel_p < 1e-11


@needs_node
def test_power_matches_vendored_python() -> None:
    cases = [
        (n, d / n)
        for n in (1, 5, 6, 10, 30, 164, 500, 2000)
        for d in sorted({1, 6, n // 20, n // 7, n // 3, n})
        if 0 < d <= n
    ] + [(1000, 0.05), (1000, 0.3), (3000, 0.08), (5000, 0.1), (14042, 0.15), (20000, 0.02)]
    results = _js([("minDetectable", [n, r]) for n, r in cases])
    worst, finite = 0.0, 0
    for (n, r), result in zip(cases, results, strict=True):
        want, got = vp.min_detectable_difference(n, r), float(result["ok"])
        assert math.isinf(want) == math.isinf(got), (n, r)
        if not math.isinf(want):
            finite += 1
            worst = max(worst, abs(got - want))
    assert finite >= 20
    print(f"{len(cases)} power cases ({finite} finite): max abs {worst:.3g}")
    assert worst < 1e-9


# --- input checking -----------------------------------------------------------------------------


@needs_node
def test_counts_input() -> None:
    assert _ok("parseCounts", [" 274", "15", "21 ", "190"]) == [274, 15, 21, 190]
    for bad in (["", "1", "1", "1"], ["1", "-1", "1", "1"], ["1", "1.5", "1", "1"], ["1", "1e3", "1", "1"],
                ["1", "72%", "1", "1"], ["0", "0", "0", "0"], ["1000000", "1", "0", "0"]):  # fmt: skip
        assert "error" in _js([("parseCounts", [bad])])[0], bad


@needs_node
def test_pasted_columns() -> None:
    assert _ok("parsePasted", "1\t1\r\n1\t0\r\n0\t1\r\n0\t0\r\n\r\n") == [1, 1, 1, 1]
    assert _ok("parsePasted", "1 0\n1, 0\n1;0\n0,1") == [0, 3, 1, 0]


@needs_node
@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "Nothing to read"),
        (" \n\n", "Nothing to read"),
        ("1 1\n1\n0 0", "Line 2: found 1 value,"),
        ("1 1\n\n0 0", "Line 2: is blank"),
        ("1\t1\n\t1", "Line 2: the result for A is missing"),
        ("1\t1\n1\t", "Line 2: the result for B is missing"),
        ("1 1 1", "Line 1: found 3 values"),
        ("a\tb\n1\t1", "leave out any header row"),
        ("1 1\n1 2", "Line 2: “2” is not 0 or 1"),
        ("1 1\n0.5 1", "is not 0 or 1"),
        ("72 75", "is not 0 or 1"),
    ],
)
def test_pasted_columns_rejected(text: str, message: str) -> None:
    assert message in _js([("parsePasted", [text])])[0].get("error", "")


# --- rates only ---------------------------------------------------------------------------------


def _p_range(n: int, passes_a: list[int], passes_b: list[int]) -> tuple[float, float]:
    """Smallest and largest p-value over every split of every pair of pass counts."""
    ps = [
        vp.mcnemar_exact(a - w, b - w)
        for a in passes_a
        for b in passes_b
        for w in range(max(0, a + b - n), min(a, b) + 1)
    ]
    return min(ps), max(ps)


@needs_node
@pytest.mark.parametrize(("n", "step"), [(40, 3), (230, 23)])
def test_rates_best_and_worst_cover_every_split(n: int, step: int) -> None:
    # Whole percentages: with 230 items several pass counts print as the same rate.
    def matching(rate: int) -> list[int]:
        return [k for k in range(n + 1) if abs(200 * k - 2 * rate * n) <= n]

    rates = [r for r in range(0, 101, step) if matching(r)]
    pairs = [(a, b) for a in rates for b in rates]
    results = _js([("ratesOnly", [[str(n), str(a), str(b)]]) for a, b in pairs])
    for (a, b), result in zip(pairs, results, strict=True):
        got = result["ok"]
        low, high = _p_range(n, matching(a), matching(b))
        assert got["exact"] == (len(matching(a)) == len(matching(b)) == 1)
        assert got["best"]["p"] == pytest.approx(low, rel=1e-11)
        assert got["worst"]["p"] == pytest.approx(high, rel=1e-11)


@needs_node
def test_rates_wording_and_errors() -> None:
    impossible = _ok("ratesReport", ["100", "72", "75"])
    assert impossible["title"] == "These rates cannot reach p < 0.05, whatever the flips"
    assert "does not show A and B are equally good" in impossible["notes"][0]
    assert _ok("ratesReport", ["1000", "72.0%", "75"])["title"] == "Cannot tell from pass rates alone"
    always = _ok("ratesReport", ["1000", "20", "80"])
    assert always["title"] == "These rates reach p < 0.05, whatever the flips"
    for bad in (["0", "1", "1"], ["10", "72", "80"], ["10", "101", "80"], ["10", "", "80"], ["10", "x", "8"]):
        assert "error" in _js([("ratesOnly", [bad])])[0], bad


# --- wording ------------------------------------------------------------------------------------


@needs_node
def test_worked_example_on_the_page() -> None:
    rows = dict(_ok("report", [274, 15, 21, 190])["rows"])
    assert rows["Difference (B − A)"] == "+1.20 points"
    assert rows["95% interval (Newcombe, paired)"] == "−1.18 points to +3.57 points"
    assert rows["Exact McNemar p-value (two-sided)"] == "0.4050"
    page = " ".join(PAGE.read_text(encoding="utf-8").split())
    assert "274, 15, 21 and 190. B passes 1.20 points more often, but p = 0.4050" in page
    assert "from −1.18 to +3.57 points" in page


@needs_node
def test_verdicts() -> None:
    def text(*counts: int) -> str:
        r = _ok("report", list(counts))
        return " ".join([r["title"], *r["notes"]])

    assert "Evidence of a difference: B did better" in text(50, 2, 20, 28)
    assert "Evidence of a difference: A did better" in text(50, 20, 2, 28)
    for counts in ((50, 0, 0, 50), (50, 0, 5, 45), (50, 10, 12, 28)):
        assert "Not settled" in text(*counts)
        assert "does not show that A and B are equally good" in text(*counts)
    assert "same result on every item" in text(50, 0, 0, 50)
    assert "No split of 5 disagreements can reach p < 0.05" in text(50, 0, 5, 45)
    assert "No split" not in text(50, 1, 5, 44)  # six disagreements could have reached it


@needs_node
def test_evidence_verdict_is_not_about_size_or_probability() -> None:
    r = _ok("report", [50, 2, 20, 28])
    assert (
        "This is not a statement about size: the difference may be too small to matter. "
        "Judge that from the interval." in r["notes"]
    )
    assert "likely" not in " ".join([r["title"], *r["notes"]]).lower()


@needs_node
def test_note_when_interval_and_p_value_disagree() -> None:
    note = (
        "The interval excludes zero, but the exact test does not reach p < 0.05. "
        "The interval is approximate and can exclude zero when the exact test does not, especially with few "
        "flips, so treat this as unsettled."
    )
    r = _ok("report", [0, 0, 3, 3])
    rows = dict(r["rows"])
    assert rows["Exact McNemar p-value (two-sided)"] == "0.2500"
    assert rows["95% interval (Newcombe, paired)"].startswith("+0.0")
    assert "Not settled" in r["title"]
    assert note in r["notes"]
    assert note not in _ok("report", [50, 10, 12, 28])["notes"]


@needs_node
def test_rounding_never_hides_a_bound_or_its_sign() -> None:
    tables = [t for t in _tables() if sum(t) > 12][::25]
    tables += [(500000, 20, 40, 499940), (999000, 0, 0, 1000), (999999, 0, 1, 0), (0, 0, 999999, 1)]
    raw = [x["ok"] for x in _js([("compare", list(t)) for t in tables])]
    shown = [dict(x["ok"]["rows"]) for x in _js([("report", [list(t)]) for t in tables])]

    def number(text: str) -> float:
        return float(text.replace("−", "-").removesuffix(" points").removesuffix("%"))

    for t, r, rows in zip(tables, raw, shown, strict=True):
        low, high = rows["95% interval (Newcombe, paired)"].split(" to ")
        for text, value in (
            (low, r["low"]),
            (high, r["high"]),
            (rows["Difference (B − A)"], r["diff"]),
            (rows["Pass rate of A"], r["rateA"]),
            (rows["Pass rate of B"], r["rateB"]),
        ):
            got, want = number(text), 100 * value
            assert got == pytest.approx(want, abs=0.00501, rel=0.051), t
            if abs(want) > 1e-10:
                assert got * want > 0, (t, text)
            if 100 - abs(want) > 1e-10:
                assert abs(got) < 100, (t, text)
        same = rows["Pass rate of A"] == rows["Pass rate of B"]
        assert same == (r["rateA"] == r["rateB"]), t


@needs_node
def test_small_intervals_in_the_text() -> None:
    better = _ok("report", [500000, 20, 40, 499940])
    assert "between 0.00" in " ".join(better["notes"])  # small, but with significant digits
    none = _ok("report", [999000, 0, 0, 1000])
    for r in (better, none):
        text = " ".join(r["notes"])
        assert not re.search(r"\b0\.0+ points", text), text


@needs_node
def test_rate_error_mentions_rounding() -> None:
    error = _js([("ratesOnly", [["3", "66.6", "66.7"]])])[0]["error"]
    assert "Pass rate of A: no whole number of passes out of 3 rounds to 66.6%" in error
    assert "rounded rather than cut short" in error
    assert _ok("ratesOnly", ["3", "66.7", "66.67"])["exact"] is True


@needs_node
def test_page_clears_old_output() -> None:
    good, bad = ["50", "2", "20", "28"], ["50", "x", "20", "28"]
    steps = [(good, "submit"), (bad, "submit"), (good, "submit")]
    steps += [(bad, "input"), (bad, "submit"), (bad, "input")]
    out = _node(DOM_RUNNER, [{"values": v, "event": e} for v, e in steps])
    assert all(o["enabled"] for o in out)
    for i in (0, 2):  # a valid submit shows a result and removes the old error
        assert "Evidence of a difference" in out[i]["result"]
        assert out[i]["error"] == "" and not any(out[i]["invalid"])
    for i in (1, 4):  # an invalid submit shows an error and removes the old result
        assert out[i]["result"] == ""
        assert "Only A passes" in out[i]["error"]
        assert out[i]["invalid"] == [False, True, False, False]
    for i in (3, 5):  # editing removes both
        assert out[i]["result"] == out[i]["error"] == "" and not any(out[i]["invalid"])


@needs_node
def test_p_value_text_never_hides_the_side_of_the_threshold() -> None:
    assert _ok("formatP", 0.049999) == "0.049999"
    assert _ok("formatP", 0.05000001) == "0.05000001"
    assert _ok("formatP", 0.00001) == "< 0.0001"
    assert _ok("formatP", 1) == "1.0000"


# --- the page and script themselves (no Node needed) --------------------------------------------


def test_missing_node_skips_locally_but_fails_in_ci() -> None:
    assert _may_skip(None, None) and _may_skip(None, "")
    assert not _may_skip(None, "true")
    assert not _may_skip("node", None) and not _may_skip("node", "true")


def test_script_is_local_and_safe() -> None:
    js = SCRIPT.read_text(encoding="utf-8")
    for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "fetch(",
                   "XMLHttpRequest", "sendBeacon", "WebSocket", "import(", "http:", "https:", "localStorage",
                   "document.cookie"):  # fmt: skip
        assert banned not in js, banned
    page = PAGE.read_text(encoding="utf-8")
    assert re.findall(r'src="([^"]+)"', page) == ["../javascripts/paired-calculator.js"]


def test_page_has_the_elements_the_script_uses() -> None:
    page = PAGE.read_text(encoding="utf-8")
    ids = re.findall(r'\bid="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    forms = re.findall(r'connect\("([^"]+)"', SCRIPT.read_text(encoding="utf-8"))
    assert forms == ["osel-counts", "osel-paste", "osel-rates"]
    for form in forms:
        assert {form, f"{form}-error", f"{form}-result"} <= set(ids)
    controls = re.findall(r'<(?:input|textarea) id="([^"]+)"', page)
    assert len(controls) == 8
    assert controls == re.findall(r'<label for="([^"]+)"', page)
    for refs in re.findall(r'aria-describedby="([^"]+)"', page):
        assert set(refs.split()) <= set(ids)
