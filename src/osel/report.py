"""Human-readable and machine-readable reports.

Text output never relies on colour: every status is spelled out as a word.
"""

from __future__ import annotations

import csv
import io
import json
from typing import Any

from osel.compare import Comparison, Regression
from osel.record import RunRecord


def _fmt(v: Any, digits: int = 4) -> str:
    if v is None:
        return "n/a"
    if isinstance(v, float):
        return f"{v:.{digits}f}"
    return str(v)


def to_json(obj: Any) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False)


def run_summary(record: RunRecord) -> dict[str, Any]:
    """Stable, machine-readable summary of a run (no per-example data)."""
    return {
        "schema_version": record.schema_version,
        "run_id": record.run_id,
        "name": record.name,
        "created_at": record.created_at,
        "osel_version": record.osel_version,
        "dataset": record.dataset,
        "metrics": record.metrics,
        "statistics": record.statistics,
        "aggregates": record.aggregates,
        "n_examples_with_errors": sum(1 for e in record.examples if e.get("errors")),
        "warnings": record.warnings,
    }


def render_run(record: RunRecord) -> str:
    conf = int(round(float(record.statistics.get("confidence", 0.95)) * 100))
    lines = [
        f"Run {record.run_id}  ({record.name})",
        f"  created:  {record.created_at}   osel {record.osel_version}",
        f"  dataset:  {record.dataset.get('path')}  "
        f"[{record.dataset.get('n_examples')} examples, {record.dataset.get('identity')}]",
        "",
        f"  {'metric':<16}{'mean':>10}{f'{conf}% CI':>22}{'n':>7}{'errors':>8}  better",
    ]
    for name, agg in record.aggregates.items():
        ci = f"[{_fmt(agg.get('ci_low'))}, {_fmt(agg.get('ci_high'))}]"
        better = "higher" if agg.get("higher_is_better") else "lower"
        flag = "  (small n)" if agg.get("small_sample") else ""
        lines.append(
            f"  {name:<16}{_fmt(agg.get('mean')):>10}{ci:>22}{agg.get('n', 0):>7}"
            f"{agg.get('n_errors', 0):>8}  {better}{flag}"
        )
    failed = [e for e in record.examples if e.get("errors")]
    if failed:
        lines += ["", f"  {len(failed)} example(s) had errors, e.g.:"]
        for e in failed[:5]:
            err = e["errors"][0]
            lines.append(f"    - {e['id']}: [{err['stage']}] {err['type']}: {err['message']}")
    if record.warnings:
        lines += ["", "  warnings:"] + [f"    - {w}" for w in record.warnings]
    return "\n".join(lines)


def _md_cell(value: str) -> str:
    """Escape a value for Markdown: a pipe would split a table cell or list item."""
    return value.replace("|", "\\|").replace("\n", " ")


def render_run_markdown(record: RunRecord) -> str:
    """Markdown report of a run, for pasting into a pull request or issue."""
    conf = int(round(float(record.statistics.get("confidence", 0.95)) * 100))
    lines = [
        f"# {_md_cell(record.name)} ({record.run_id})",
        "",
        f"Created: {record.created_at} · osel {record.osel_version}",
        f"Dataset: {_md_cell(str(record.dataset.get('path')))} "
        f"[{record.dataset.get('n_examples')} examples, {_md_cell(str(record.dataset.get('identity')))}]",
        "",
        f"| metric | mean | {conf}% CI | n | errors |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, agg in record.aggregates.items():
        ci = f"[{_fmt(agg.get('ci_low'))}, {_fmt(agg.get('ci_high'))}]"
        lines.append(
            f"| {_md_cell(name)} | {_fmt(agg.get('mean'))} | {ci} | "
            f"{agg.get('n', 0)} | {agg.get('n_errors', 0)} |"
        )
    if record.warnings:
        lines += ["", "## Warnings"] + [f"- {_md_cell(w)}" for w in record.warnings]
    return "\n".join(lines)


def render_run_csv(record: RunRecord) -> str:
    """CSV report of a run with one row per example (id, metric scores, error count)."""
    metric_names: list[str] = list(record.metrics.keys())
    seen = set(metric_names)
    for name in record.aggregates:
        if name not in seen:
            metric_names.append(name)
            seen.add(name)
    for example in record.examples:
        for name in example.get("scores") or {}:
            if name not in seen:
                metric_names.append(name)
                seen.add(name)

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["id", *metric_names, "errors"])
    for example in record.examples:
        scores = example.get("scores") or {}
        errors = example.get("errors") or []
        row = [
            example.get("id", ""),
            *["" if scores.get(name) is None else scores[name] for name in metric_names],
            len(errors),
        ]
        writer.writerow(row)
    return buf.getvalue().removesuffix("\n")


def render_comparison(cmp: Comparison) -> str:
    conf = int(round(cmp.confidence * 100))
    lines = [f"Compare baseline {cmp.baseline_run}  ->  current {cmp.current_run}"]
    if cmp.issues:
        lines.append("  INCOMPATIBLE — showing aggregate deltas only, no paired statistics:")
        lines += [f"    - {i}" for i in cmp.issues]
    lines += [
        "",
        f"  {'metric':<16}{'baseline':>10}{'current':>10}{'delta':>10}{'n':>7}"
        f"{f'paired {conf}% CI':>26}  result",
    ]
    for mc in cmp.metrics:
        ci = (
            f"[{_fmt(mc.paired_ci_low)}, {_fmt(mc.paired_ci_high)}]"
            if mc.paired_ci_low is not None
            else "n/a"
        )
        note = ""
        if mc.ci_excludes_zero is False and mc.direction in ("improved", "degraded"):
            note = " (CI includes 0)"
        elif mc.ci_note is not None and mc.direction in ("improved", "degraded"):
            note = " (CI not informative)"
        delta = f"{mc.delta:+.4f}" if mc.delta is not None else "n/a"
        # Show the means the delta was computed from, so every row adds up.
        shared = mc.scored_sets_differ and mc.paired_n > 0
        b_mean = mc.paired_baseline_mean if shared else mc.baseline_mean
        c_mean = mc.paired_current_mean if shared else mc.current_mean
        lines.append(
            f"  {mc.metric:<16}{_fmt(b_mean):>10}{_fmt(c_mean):>10}"
            f"{delta:>10}{mc.paired_n:>7}{ci:>26}  {mc.direction.upper()}{note}"
        )
    for mc in cmp.metrics:
        if mc.scored_sets_differ:
            lines.append(
                f"  {mc.metric}: failed examples {mc.baseline_n_errors} -> {mc.current_n_errors}; "
                f"compared on the {mc.paired_n} scored in both runs (each run's own mean: "
                f"{_fmt(mc.baseline_mean)} over {mc.baseline_n} -> "
                f"{_fmt(mc.current_mean)} over {mc.current_n})"
            )
        elif mc.current_n_errors != mc.baseline_n_errors:
            lines.append(
                f"  {mc.metric}: failed examples {mc.baseline_n_errors} -> {mc.current_n_errors} "
                f"(scored {mc.baseline_n} -> {mc.current_n}; means use scored examples only)"
            )
    for mc in cmp.metrics:
        if mc.paired_method == "exact-binary" and mc.mcnemar_p is not None:
            # b counts 1 -> 0 and c counts 0 -> 1; which of them is worse depends on the metric.
            worse, better = mc.discordant_b, mc.discordant_c
            if not mc.higher_is_better:
                worse, better = better, worse
            lines.append(
                f"  {mc.metric}: exact paired interval (Newcombe score); flips "
                f"{worse} worse, {better} better; McNemar exact p = {mc.mcnemar_p:.4g}"
            )
    if cmp.missing_in_current:
        lines.append(f"  missing in current: {', '.join(cmp.missing_in_current)}")
    if cmp.new_in_current:
        lines.append(f"  new in current: {', '.join(cmp.new_in_current)}")
    if cmp.warnings:
        lines += ["", "  warnings:"] + [f"    - {w}" for w in cmp.warnings]
    return "\n".join(lines)


def render_check(cmp: Comparison, regressions: list[Regression]) -> str:
    head = render_comparison(cmp)
    if not regressions:
        return head + "\n\nCHECK PASSED: no metric degraded beyond its tolerance."
    lines = [head, "", f"CHECK FAILED: {len(regressions)} regression(s)"]
    lines += [f"  - {r.metric}: {r.reason}" for r in regressions]
    return "\n".join(lines)
