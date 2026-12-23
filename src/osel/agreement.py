"""Agreement between two raters on the same items, e.g. human labels vs an LLM judge.

Inputs are two label sets keyed by example ID: osel run records (one metric's per-example
scores) or plain label files. Items are aligned by ID with the same rule as ``osel compare``:
statistics use only IDs present (and labelled) on both sides; IDs on one side only are
listed and warned about, and no shared IDs is an error.

What is reported depends on the kind of label:

- **categorical** (pass/fail, A/B/tie, ...): raw agreement with a Wilson interval, Cohen's kappa
  with a bootstrap interval, the confusion matrix and, for two categories, prevalence/bias
  indices, PABAK and positive/negative agreement. With a reference rater: sensitivity,
  specificity, PPV and NPV of the other rater, each with a Wilson interval.
- **ordinal** (integer scores on a short scale, e.g. 1-5): everything above, plus
  quadratic-weighted kappa, Spearman, Pearson and the mean difference, with intervals.
- **numeric** (continuous scores): Pearson, Spearman and the mean difference (B - A), with
  intervals; mean absolute difference.

Bootstrap intervals resample items with ``random.Random(seed)`` exactly as
``stats.paired_difference`` does; the mean-difference interval *is* ``paired_difference``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from osel import _jsonio, stats
from osel.errors import InvalidInputError
from osel.record import RunRecord

KINDS = ("auto", "categorical", "ordinal", "numeric")
ORDINAL_MAX_LEVELS = 10
# A dominant category at or above this share of all labels makes kappa hard to interpret.
PREVALENCE_WARN = 0.8
# If a statistic is undefined on more than this share of bootstrap resamples, no interval is
# reported: dropping those resamples biases the interval (simulated coverage fell to 0.25).
MAX_UNDEFINED_SHARE = 0.05
# A label used fewer than this many times (or on under 10% of items) by either rater.
MINORITY_MIN_COUNT = 10
MINORITY_MIN_SHARE = 0.10

Label = int | float | str


@dataclass
class LabelSet:
    """Labels keyed by example ID, read from one file."""

    name: str
    labels: dict[str, Label]
    source: str  # "run" or "labels"
    metric: str | None = None
    unlabelled: list[str] = field(default_factory=list)  # IDs present with no label (null / no score)


@dataclass
class Estimate:
    estimate: float | None
    ci_low: float | None = None
    ci_high: float | None = None
    method: str = ""
    note: str | None = None
    n_undefined_resamples: int | None = None
    # Set when the interval is unreliable or withheld (resamples where the statistic was undefined).
    ci_note: str | None = None


@dataclass
class Proportion:
    k: int
    n: int
    estimate: float | None
    ci_low: float | None
    ci_high: float | None
    method: str = "wilson"


@dataclass
class ReferenceCheck:
    reference: str  # name of the rater treated as ground truth
    rater: str
    positive: Label
    true_pos: int
    false_neg: int
    false_pos: int
    true_neg: int
    sensitivity: Proportion
    specificity: Proportion
    ppv: Proportion
    npv: Proportion


@dataclass
class BinarySummary:
    positive: Label
    prevalence_index: float
    bias_index: float
    pabak: float
    positive_agreement: float | None
    negative_agreement: float | None


@dataclass
class AgreementReport:
    a_name: str
    b_name: str
    kind: str
    n: int
    confidence: float
    n_resamples: int
    seed: int
    only_in_a: list[str] = field(default_factory=list)
    only_in_b: list[str] = field(default_factory=list)
    unlabelled_a: int = 0
    unlabelled_b: int = 0
    categories: list[Label] | None = None
    confusion_matrix: list[list[int]] | None = None  # rows = A, columns = B
    raw_agreement: Proportion | None = None
    kappa: Estimate | None = None
    weighted_kappa: Estimate | None = None
    binary: BinarySummary | None = None
    reference_check: ReferenceCheck | None = None
    pearson: Estimate | None = None
    spearman: Estimate | None = None
    mean_difference: Estimate | None = None  # mean of (B - A)
    mean_abs_difference: float | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- loading --------------------------------------------------------------------------------


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKeyError(key)
        out[key] = value
    return out


class _DuplicateKeyError(ValueError):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


def _loads(path: Path, text: str, where: str = "") -> Any:
    """json.loads that rejects duplicate object keys (the last one would silently win)."""
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except _DuplicateKeyError as exc:
        raise InvalidInputError(f"{path}{where}: duplicate key {exc.key!r} in a JSON object") from None
    except json.JSONDecodeError:
        raise
    except RecursionError:
        raise InvalidInputError(f"{path}{where}: JSON is nested too deeply") from None
    except ValueError as exc:  # integers over Python's digit limit
        raise InvalidInputError(f"{path}{where}: {exc}") from None


def _item_id(path: str, raw: Any, where: str) -> str:
    if raw is None or isinstance(raw, (bool, dict, list)) or (isinstance(raw, str) and not raw):
        raise InvalidInputError(f"{path}: {where} has a missing or invalid 'id' ({raw!r})")
    return str(raw)


def _check_label(path: str, item_id: str, value: Any) -> Label | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise InvalidInputError(f"{path}: label for {item_id!r} is not finite ({value})")
        return value
    if isinstance(value, str):
        return value
    raise InvalidInputError(
        f"{path}: label for {item_id!r} must be a string, number or boolean, got {type(value).__name__}"
    )


def _labels_from_rows(path: str, rows: Sequence[Any], field_name: str) -> tuple[dict[str, Label], list[str]]:
    labels: dict[str, Label] = {}
    unlabelled: list[str] = []
    seen: set[str] = set()
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict) or "id" not in row:
            raise InvalidInputError(f"{path}: row {i} must be an object with an 'id' field")
        item_id = _item_id(path, row["id"], f"row {i}")
        if item_id in seen:
            raise InvalidInputError(f"{path}: duplicate id {item_id!r} (row {i})")
        seen.add(item_id)
        if field_name not in row:
            raise InvalidInputError(f"{path}: row {i} has no {field_name!r} field")
        value = _check_label(path, item_id, row[field_name])
        if value is None:
            unlabelled.append(item_id)
        else:
            labels[item_id] = value
    return labels, unlabelled


def load_labels(path: str | Path, *, metric: str | None = None, field_name: str = "label") -> LabelSet:
    """Read labels keyed by example ID from a run record or a label file.

    Accepted formats:

    - an osel run record (``schema_version`` + ``examples``): the per-example scores of
      ``metric`` (optional when the run has exactly one metric);
    - a JSON object ``{"id": label, ...}``;
    - a JSON array, or JSON Lines, of objects ``{"id": ..., "label": ...}`` (``field_name``
      picks another field).

    Labels may be strings, numbers or booleans (true/false read as 1/0); ``null`` means
    "not labelled" and the item is left out.
    """
    p = Path(path)
    if not p.is_file():
        raise InvalidInputError(f"label file not found: {p}")
    text = p.read_text(encoding="utf-8")
    name = p.stem
    data: Any = None
    # A .jsonl file is always JSON Lines (a one-line file would also parse as one JSON object).
    is_json = p.suffix.lower() != ".jsonl"
    if is_json:
        try:
            data = _loads(p, text)
        except json.JSONDecodeError:
            is_json = False
    if not is_json:
        rows = []
        for lineno, line in _jsonio.json_lines(text):
            if not line.strip():
                continue
            try:
                rows.append(_loads(p, line, f" line {lineno}"))
            except json.JSONDecodeError as exc:
                raise InvalidInputError(f"{p}: line {lineno} is not valid JSON: {exc}") from exc
        if not rows:
            raise InvalidInputError(f"{p}: no labels found")
        labels, unlabelled = _labels_from_rows(str(p), rows, field_name)
        return LabelSet(name, labels, "labels", unlabelled=unlabelled)

    if isinstance(data, dict) and "schema_version" in data and "examples" in data:
        run = RunRecord.from_dict(data)
        names = list(run.metrics)
        if metric is None:
            if len(names) != 1:
                raise InvalidInputError(f"{p}: choose a metric with --metric", [f"metrics: {names}"])
            metric = names[0]
        if metric not in run.metrics:
            raise InvalidInputError(f"{p}: metric {metric!r} is not in this run", names)
        labels = {}
        unlabelled = []
        seen: set[str] = set()
        for i, ex in enumerate(run.examples, 1):
            item_id = _item_id(str(p), ex.get("id") if isinstance(ex, dict) else None, f"example {i}")
            if item_id in seen:
                raise InvalidInputError(f"{p}: duplicate example id {item_id!r} (example {i})")
            seen.add(item_id)
            value = (ex.get("scores") or {}).get(metric)
            checked = _check_label(str(p), item_id, value)
            if checked is None:
                unlabelled.append(item_id)
            else:
                labels[item_id] = checked
        return LabelSet(run.name or name, labels, "run", metric=metric, unlabelled=unlabelled)
    if isinstance(data, dict):
        labels = {}
        unlabelled = []
        for key, value in data.items():
            checked = _check_label(str(p), key, value)
            if checked is None:
                unlabelled.append(key)
            else:
                labels[key] = checked
        return LabelSet(name, labels, "labels", unlabelled=unlabelled)
    if isinstance(data, list):
        labels, unlabelled = _labels_from_rows(str(p), data, field_name)
        return LabelSet(name, labels, "labels", unlabelled=unlabelled)
    raise InvalidInputError(f"{p}: expected a run record, a JSON object, an array or JSON Lines")


# --- analysis -------------------------------------------------------------------------------


def _is_number(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def infer_kind(values: Sequence[Label]) -> str:
    """categorical for strings or 0/1; ordinal for <= 10 integer levels; numeric otherwise."""
    if not all(_is_number(v) for v in values):
        return "categorical"
    levels = set(values)
    if levels <= {0, 1}:
        return "categorical"
    if all(float(v).is_integer() for v in levels) and len(levels) <= ORDINAL_MAX_LEVELS:
        return "ordinal"
    return "numeric"


def _canon(v: Label) -> Label:
    """Use one representative for numerically equal labels (1 and 1.0)."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _resolve_positive(positive: str | Label | None, categories: list[Label]) -> Label | None:
    if positive is None:
        return None
    for c in categories:
        if c == positive or str(c) == str(positive):
            return c
        if _is_number(c) and isinstance(positive, str):
            try:
                if float(positive) == c:
                    return c
            except ValueError:
                pass
    raise InvalidInputError(
        f"--positive {positive!r} is not one of the observed labels", [repr(c) for c in categories]
    )


def _default_positive(categories: list[Label]) -> Label | None:
    """1 for 0/1 labels; otherwise there is no safe default."""
    if len(categories) <= 2 and all(_is_number(c) for c in categories) and set(categories) <= {0, 1}:
        return 1
    return None


def _boot(
    a: Sequence[Any], b: Sequence[Any], fn: Any, conf: float, n_resamples: int, seed: int
) -> tuple[float | None, float | None, int]:
    ci = stats.paired_bootstrap_ci(a, b, fn, confidence=conf, n_resamples=n_resamples, seed=seed)
    if ci.interval is None:
        return None, None, ci.n_undefined
    return ci.interval.low, ci.interval.high, ci.n_undefined


def _estimate(
    a: Sequence[Any], b: Sequence[Any], fn: Any, conf: float, n_resamples: int, seed: int,
    undefined_note: str,
) -> Estimate:
    point = fn(a, b)
    if point is None:
        return Estimate(None, method="bootstrap", note=undefined_note)
    low, high, undefined = _boot(a, b, fn, conf, n_resamples, seed)
    est = Estimate(point, low, high, "bootstrap", None, undefined)
    if undefined:
        share = undefined / n_resamples
        if share > MAX_UNDEFINED_SHARE:
            est.ci_low = est.ci_high = None
            est.ci_note = (
                f"no interval: undefined on {share:.1%} of resamples (more than "
                f"{MAX_UNDEFINED_SHARE:.0%}); a bootstrap interval without them is not trustworthy"
            )
        else:
            est.ci_note = f"unreliable: undefined on {share:.1%} of resamples, which were left out"
    return est


def _proportion(k: int, n: int, conf: float) -> Proportion:
    if n == 0:
        return Proportion(k, n, None, None, None)
    iv = stats.wilson(k, n, conf)
    return Proportion(k, n, k / n, iv.low, iv.high)


def agreement(
    a: Mapping[str, Label],
    b: Mapping[str, Label],
    *,
    a_name: str = "A",
    b_name: str = "B",
    kind: str = "auto",
    reference: str | None = None,
    positive: str | Label | None = None,
    confidence: float = 0.95,
    n_resamples: int = 1000,
    seed: int = 0,
) -> AgreementReport:
    """Agreement statistics for two raters' labels keyed by example ID.

    ``reference``: ``"a"`` or ``"b"`` makes that side ground truth and adds sensitivity,
    specificity, PPV and NPV of the other side for the ``positive`` category (default 1 for
    0/1 labels; required otherwise).
    """
    if kind not in KINDS:
        raise InvalidInputError(f"unknown kind {kind!r}", [f"choose one of: {', '.join(KINDS)}"])
    if reference not in (None, "a", "b"):
        raise InvalidInputError("reference must be 'a' or 'b'")
    if not 0 < confidence < 1:
        raise InvalidInputError("confidence must be between 0 and 1")
    if n_resamples < 1:
        raise InvalidInputError("the number of resamples must be at least 1")

    ids = sorted(set(a) & set(b))
    only_a = sorted(set(a) - set(b))
    only_b = sorted(set(b) - set(a))
    if not ids:
        raise InvalidInputError(
            f"{a_name} and {b_name} share no labelled example IDs",
            [f"{a_name}: {len(a)} labelled, {b_name}: {len(b)} labelled"],
        )
    xs = [_canon(a[i]) for i in ids]
    ys = [_canon(b[i]) for i in ids]
    numeric_a = all(_is_number(v) for v in xs)
    numeric_b = all(_is_number(v) for v in ys)
    if numeric_a != numeric_b:
        raise InvalidInputError(
            f"{a_name} and {b_name} use different label types (numbers vs text)",
            ["map both to the same labels first, e.g. 1/0 or 'pass'/'fail'"],
        )
    if kind == "auto":
        kind = infer_kind(xs + ys)
    if kind in ("ordinal", "numeric") and not numeric_a:
        raise InvalidInputError(f"--kind {kind} needs numeric labels")

    n = len(ids)
    report = AgreementReport(
        a_name=a_name, b_name=b_name, kind=kind, n=n, confidence=confidence,
        n_resamples=n_resamples, seed=seed, only_in_a=only_a, only_in_b=only_b,
    )
    warnings = report.warnings
    if only_a or only_b:
        warnings.append(
            f"{len(only_a)} labelled ID(s) only in {a_name} and {len(only_b)} only in {b_name} were "
            f"left out; statistics use the {n} IDs labelled on both sides. If the missing items are "
            "not a random subset (e.g. the judge failed on hard items), agreement is overstated"
        )
    if n < stats.SMALL_SAMPLE:
        warnings.append(
            f"only {n} paired items; intervals are wide and bootstrap intervals are unreliable "
            f"below {stats.SMALL_SAMPLE}"
        )

    if kind in ("categorical", "ordinal"):
        _categorical(report, xs, ys, reference, positive)
    elif reference is not None or positive is not None:
        raise InvalidInputError("--reference/--positive need categorical or ordinal labels")
    if kind in ("ordinal", "numeric"):
        _numeric(report, [float(v) for v in xs], [float(v) for v in ys])

    for label, est in (
        ("kappa", report.kappa), ("weighted kappa", report.weighted_kappa),
        ("Pearson", report.pearson), ("Spearman", report.spearman),
    ):
        if est is not None and est.n_undefined_resamples:
            share = est.n_undefined_resamples / n_resamples
            verdict = (
                "no interval is reported"
                if share > MAX_UNDEFINED_SHARE
                else "the interval is unreliable (too narrow or shifted)"
            )
            warnings.append(
                f"{label}: undefined on {est.n_undefined_resamples} of {n_resamples} resamples "
                f"({share:.1%}), usually because a rare label vanished from the resample; {verdict}. "
                "Label more items of the rare category"
            )
    return report


def _categorical(
    report: AgreementReport, xs: list[Label], ys: list[Label], reference: str | None,
    positive: str | Label | None,
) -> None:
    conf, b_res, seed = report.confidence, report.n_resamples, report.seed
    cats = stats.sorted_categories(xs + ys)
    report.categories = cats
    report.confusion_matrix = stats.confusion_matrix(xs, ys, cats)
    n = report.n
    agree = sum(1 for x, y in zip(xs, ys, strict=True) if x == y)
    report.raw_agreement = _proportion(agree, n, conf)
    weights = stats.kappa_weights(cats)

    def kappa(a: list[Label], b: list[Label]) -> float | None:
        return stats._kappa_from_matrix(stats.confusion_matrix(a, b, cats), weights)

    report.kappa = _estimate(
        xs, ys, kappa, conf, b_res, seed,
        "undefined: both raters gave every item the same single label",
    )
    if report.kind == "ordinal":
        qw = stats.kappa_weights(cats, "quadratic")

        def wkappa(a: list[Label], b: list[Label]) -> float | None:
            return stats._kappa_from_matrix(stats.confusion_matrix(a, b, cats), qw)

        report.weighted_kappa = _estimate(
            xs, ys, wkappa, conf, b_res, seed,
            "undefined: both raters gave every item the same single label",
        )

    pos = _resolve_positive(positive, cats)
    if pos is None:
        pos = _default_positive(cats)
    if len(cats) == 2:
        binary_pos = pos if pos is not None else cats[-1]
        t = stats.two_by_two(xs, ys, binary_pos)
        report.binary = BinarySummary(
            positive=binary_pos,
            prevalence_index=t.prevalence_index(),
            bias_index=t.bias_index(),
            pabak=t.pabak(),
            positive_agreement=t.positive_agreement(),
            negative_agreement=t.negative_agreement(),
        )
    _prevalence_warnings(report, xs, ys, cats)
    # Two numeric levels (e.g. 1/2) are binary labels too, even when treated as ordinal.
    if (report.kind == "categorical" and len(cats) >= 2) or len(cats) == 2:
        _minority_warning(report, xs, ys, cats)
    if report.kind == "ordinal":
        _spacing_warning(report, cats)

    if reference is not None:
        if pos is None:
            raise InvalidInputError(
                "--reference needs --positive LABEL to say which label is the positive class",
                [f"labels: {', '.join(repr(c) for c in cats)}"],
            )
        truth, rated = (xs, ys) if reference == "a" else (ys, xs)
        ref_name, rater = (
            (report.a_name, report.b_name) if reference == "a" else (report.b_name, report.a_name)
        )
        t = stats.two_by_two(truth, rated, pos)
        tp, fn, fp, tn = t.both_pos, t.a_only, t.b_only, t.both_neg
        report.reference_check = ReferenceCheck(
            reference=ref_name, rater=rater, positive=pos,
            true_pos=tp, false_neg=fn, false_pos=fp, true_neg=tn,
            sensitivity=_proportion(tp, tp + fn, conf),
            specificity=_proportion(tn, tn + fp, conf),
            ppv=_proportion(tp, tp + fp, conf),
            npv=_proportion(tn, tn + fn, conf),
        )
        if tp + fn == 0:
            report.warnings.append(
                f"{ref_name} has no {pos!r} items, so sensitivity cannot be estimated"
            )
        if tn + fp == 0:
            report.warnings.append(
                f"{ref_name} has no non-{pos!r} items, so specificity cannot be estimated"
            )


def _prevalence_warnings(
    report: AgreementReport, xs: list[Label], ys: list[Label], cats: list[Label]
) -> None:
    n = report.n
    pooled = xs + ys
    counts = {c: 0 for c in cats}
    for v in pooled:
        counts[v] += 1
    top = max(cats, key=lambda c: counts[c])
    share = counts[top] / (2 * n)
    k = report.kappa.estimate if report.kappa else None
    ra = report.raw_agreement.estimate if report.raw_agreement else None
    if len(cats) >= 2 and share >= PREVALENCE_WARN:
        detail = (
            f" (raw agreement {ra:.3f}, kappa {k:.3f})" if k is not None and ra is not None else ""
        )
        report.warnings.append(
            f"label {top!r} makes up {share:.0%} of all labels{detail}. When one category "
            "dominates, kappa can be low even when agreement is high (the kappa paradox, "
            "Feinstein & Cicchetti 1990); read kappa together with raw agreement, the confusion "
            "matrix and, for two categories, PABAK and positive/negative agreement"
        )
    if report.binary is not None and abs(report.binary.bias_index) >= 0.1:
        a_rate = sum(1 for v in xs if v == report.binary.positive) / n
        b_rate = sum(1 for v in ys if v == report.binary.positive) / n
        report.warnings.append(
            f"the raters use {report.binary.positive!r} at different rates ({report.a_name} "
            f"{a_rate:.0%}, {report.b_name} {b_rate:.0%}); a systematic bias like this "
            "is not visible in kappa alone"
        )


def _minority_warning(
    report: AgreementReport, xs: list[Label], ys: list[Label], cats: list[Label]
) -> None:
    """Warn up front when a label is rare for either rater: kappa's interval is then fragile."""
    n = report.n
    limit = max(MINORITY_MIN_COUNT, MINORITY_MIN_SHARE * n)
    rare = []
    for name, labels in ((report.a_name, xs), (report.b_name, ys)):
        for c in cats:
            k = sum(1 for v in labels if v == c)
            if k < limit:
                rare.append(f"{name} uses {c!r} for {k} of {n} items")
    if rare:
        report.warnings.append(
            "rare label: " + "; ".join(rare) + f" (fewer than {MINORITY_MIN_COUNT} or under "
            f"{MINORITY_MIN_SHARE:.0%}). Kappa and its interval depend heavily on these few items, "
            "and bootstrap coverage falls below the nominal level"
        )


def _spacing_warning(report: AgreementReport, cats: list[Label]) -> None:
    values = [float(c) for c in cats]
    steps = {round(b - a, 12) for a, b in zip(values, values[1:], strict=False)}
    if len(steps) > 1:
        report.warnings.append(
            f"label levels {', '.join(str(c) for c in cats)} are not evenly spaced. Weighted kappa "
            "weights disagreements by label values, so it differs from tools that weight by "
            "position (e.g. scikit-learn's cohen_kappa_score without labels=); say which one you "
            "report"
        )


def _numeric(report: AgreementReport, xs: list[float], ys: list[float]) -> None:
    conf, b_res, seed = report.confidence, report.n_resamples, report.seed
    note = "undefined: at least one rater gave every item the same score"
    report.pearson = _estimate(xs, ys, stats.pearson, conf, b_res, seed, note)
    report.spearman = _estimate(xs, ys, stats.spearman, conf, b_res, seed, note)
    paired = stats.paired_difference(xs, ys, confidence=conf, n_resamples=b_res, seed=seed)
    assert paired is not None  # n >= 1 is checked by the caller
    iv = paired.interval
    report.mean_difference = Estimate(
        paired.mean_diff, iv.low if iv else None, iv.high if iv else None, "bootstrap",
        n_undefined_resamples=0,
    )
    report.mean_abs_difference = math.fsum(abs(y - x) for x, y in zip(xs, ys, strict=True)) / len(xs)


# --- rendering ------------------------------------------------------------------------------


def _fmt(v: float | None, digits: int = 3) -> str:
    return "n/a" if v is None else f"{v:.{digits}f}"


def _ci(low: float | None, high: float | None, conf: float) -> str:
    if low is None or high is None:
        return ""
    return f"  {conf:.0%} CI [{low:.3f}, {high:.3f}]"


def _row(label: str, est: Estimate | None, conf: float) -> str | None:
    if est is None:
        return None
    if est.estimate is None:
        return f"  {label:<24} n/a ({est.note})"
    note = f"  ({est.ci_note})" if est.ci_note else ""
    return f"  {label:<24} {est.estimate:+.3f}{_ci(est.ci_low, est.ci_high, conf)}{note}"


def render_agreement(r: AgreementReport) -> str:
    conf = r.confidence
    lines = [
        f"Agreement: {r.a_name} (A) vs {r.b_name} (B)",
        f"Items: {r.n} labelled by both ({len(r.only_in_a)} only in A, {len(r.only_in_b)} only in B)",
        f"Kind: {r.kind}" + (f" ({len(r.categories)} labels)" if r.categories is not None else ""),
        "",
    ]
    if r.raw_agreement is not None:
        p = r.raw_agreement
        lines.append(
            f"  {'Raw agreement':<24} {_fmt(p.estimate)} ({p.k}/{p.n}){_ci(p.ci_low, p.ci_high, conf)} Wilson"
        )
    for label, est in (
        ("Cohen's kappa", r.kappa), ("Weighted kappa (quad.)", r.weighted_kappa),
        ("Spearman", r.spearman), ("Pearson", r.pearson), ("Mean difference (B - A)", r.mean_difference),
    ):
        row = _row(label, est, conf)
        if row is not None:
            lines.append(row)
    if r.mean_abs_difference is not None:
        lines.append(f"  {'Mean |B - A|':<24} {r.mean_abs_difference:.3f}")
    if r.binary is not None:
        bs = r.binary
        lines.append(
            f"  {'PABAK':<24} {bs.pabak:+.3f}   prevalence index {bs.prevalence_index:+.3f}, "
            f"bias index {bs.bias_index:+.3f} (positive = {bs.positive!r})"
        )
        lines.append(
            f"  {'Positive agreement':<24} {_fmt(bs.positive_agreement)}   negative agreement "
            f"{_fmt(bs.negative_agreement)}"
        )
    if r.categories is not None and r.confusion_matrix is not None:
        heads = [str(c) for c in r.categories]
        width = max([len(h) for h in heads] + [len(str(r.n)), 4])
        lines += ["", "Confusion matrix (rows: A, columns: B)"]
        lines.append(" " * (width + 4) + " ".join(h.rjust(width) for h in heads))
        for h, counts in zip(heads, r.confusion_matrix, strict=True):
            lines.append(f"  {h.rjust(width)}  " + " ".join(str(v).rjust(width) for v in counts))
    if r.reference_check is not None:
        rc = r.reference_check
        lines += ["", f"{rc.rater} judged against reference {rc.reference} (positive = {rc.positive!r})"]
        for label, p in (
            ("Sensitivity", rc.sensitivity), ("Specificity", rc.specificity),
            ("PPV (precision)", rc.ppv), ("NPV", rc.npv),
        ):
            lines.append(
                f"  {label:<24} {_fmt(p.estimate)} ({p.k}/{p.n}){_ci(p.ci_low, p.ci_high, conf)} Wilson"
            )
    if r.warnings:
        lines += ["", "Warnings:"] + [f"  - {w}" for w in r.warnings]
    return "\n".join(lines)
