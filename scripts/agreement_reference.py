"""Cross-check osel's agreement statistics against scikit-learn, SciPy and statsmodels.

Not part of the test suite and not a dependency: run it in a throwaway virtualenv,

    python -m venv /tmp/refvenv
    /tmp/refvenv/bin/pip install scikit-learn scipy statsmodels numpy pyyaml
    PYTHONPATH=src /tmp/refvenv/bin/python scripts/agreement_reference.py

It (1) writes the input cases to tests/fixtures/agreement/cases.json (deterministic, standard
library RNG), (2) computes every statistic with the reference libraries, and (3) writes those
values to tests/fixtures/agreement/reference.json, which tests/test_agreement.py checks osel
against. Bootstrap intervals cannot match exactly (different random draws), so the reference
file stores SciPy's percentile-bootstrap interval with 20000 resamples and the test allows a
small tolerance.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "agreement"


def make_cases() -> list[dict]:
    rng = random.Random(20261221)  # noqa: S311 - test data, not cryptography
    cases: list[dict] = []

    def add(name: str, kind: str, a: list, b: list, **extra: object) -> None:
        cases.append({"name": name, "kind": kind, "a": a, "b": b, **extra})

    # binary, correlated raters
    a = [1 if rng.random() < 0.6 else 0 for _ in range(50)]
    b = [x if rng.random() < 0.8 else 1 - x for x in a]
    add("binary_random_n50", "categorical", a, b, positive=1)
    # binary, rare positive class (kappa paradox territory)
    a = [1 if rng.random() < 0.08 else 0 for _ in range(120)]
    b = [x if rng.random() < 0.92 else 1 - x for x in a]
    add("binary_rare_n120", "categorical", a, b, positive=1)
    # three string categories
    cats = ["A", "B", "tie"]
    a = [rng.choice(cats) for _ in range(80)]
    b = [x if rng.random() < 0.7 else rng.choice(cats) for x in a]
    add("three_class_n80", "categorical", a, b)
    # ordinal 1-5
    a = [rng.choice([1, 2, 3, 3, 4, 4, 5]) for _ in range(100)]
    b = [max(1, min(5, x + rng.choice([-1, 0, 0, 0, 1, 1]))) for x in a]
    add("ordinal_1to5_n100", "ordinal", a, b)
    # ordinal with an unused scale point (3 never used): weights use values, not positions
    a = [rng.choice([1, 2, 4, 5]) for _ in range(40)]
    b = [x if rng.random() < 0.6 else rng.choice([1, 2, 4, 5]) for x in a]
    add("ordinal_gap_n40", "ordinal", a, b)
    # continuous scores with ties
    a = [round(rng.gauss(0.6, 0.2), 1) for _ in range(40)]
    b = [round(x + rng.gauss(0.05, 0.1), 1) for x in a]
    add("numeric_ties_n40", "numeric", a, b)
    # edge cases
    add("perfect_binary", "categorical", [0, 1, 1, 0, 1, 1, 0, 1], [0, 1, 1, 0, 1, 1, 0, 1], positive=1)
    add("total_disagreement", "categorical", [0, 1, 0, 1, 0, 1], [1, 0, 1, 0, 1, 0], positive=1)
    add("one_rater_constant", "categorical", [1] * 10, [1, 1, 1, 0, 1, 1, 1, 1, 0, 1], positive=1)
    add("n2_numeric", "numeric", [0.1, 0.9], [0.3, 0.4])
    return cases


def reference(case: dict) -> dict:
    import numpy as np
    from scipy import stats as ss
    from sklearn.metrics import cohen_kappa_score, confusion_matrix
    from statsmodels.stats.proportion import proportion_confint

    a, b = case["a"], case["b"]
    out: dict = {"name": case["name"]}
    rs = np.random.default_rng(12345)

    def boot(stat):  # noqa: ANN001
        res = ss.bootstrap(
            (np.array(a), np.array(b)), stat, paired=True, vectorized=False,
            n_resamples=20000, method="percentile", confidence_level=0.95, random_state=rs,
        )
        return [float(res.confidence_interval.low), float(res.confidence_interval.high)]

    if case["kind"] in ("categorical", "ordinal"):
        cats = sorted(set(a) | set(b))
        out["categories"] = cats
        out["confusion_matrix"] = confusion_matrix(a, b, labels=cats).tolist()
        k = cohen_kappa_score(a, b, labels=cats)
        out["kappa"] = None if np.isnan(k) else float(k)
        agree = sum(x == y for x, y in zip(a, b, strict=True))
        lo, hi = proportion_confint(agree, len(a), alpha=0.05, method="wilson")
        out["raw_agreement"] = [agree / len(a), float(lo), float(hi)]
        if case["name"] in ("binary_random_n50", "binary_rare_n120", "three_class_n80"):
            out["kappa_boot"] = boot(lambda x, y: cohen_kappa_score(x, y, labels=cats))
        if "positive" in case:
            p = case["positive"]
            tp = sum(x == p and y == p for x, y in zip(a, b, strict=True))
            fn = sum(x == p and y != p for x, y in zip(a, b, strict=True))
            fp = sum(x != p and y == p for x, y in zip(a, b, strict=True))
            tn = sum(x != p and y != p for x, y in zip(a, b, strict=True))
            for key, k_, n_ in (("sensitivity", tp, tp + fn), ("specificity", tn, tn + fp),
                                ("ppv", tp, tp + fp), ("npv", tn, tn + fn)):
                if n_:
                    lo, hi = proportion_confint(k_, n_, alpha=0.05, method="wilson")
                    out[key] = [k_ / n_, float(lo), float(hi)]
                else:
                    out[key] = None
    if case["kind"] == "ordinal":
        full = list(range(min(out["categories"]), max(out["categories"]) + 1))
        out["weighted_kappa"] = float(cohen_kappa_score(a, b, labels=full, weights="quadratic"))
        out["weighted_kappa_boot"] = boot(
            lambda x, y: cohen_kappa_score(x, y, labels=full, weights="quadratic")
        )
    if case["kind"] in ("ordinal", "numeric"):
        out["pearson"] = float(ss.pearsonr(a, b).statistic)
        out["spearman"] = float(ss.spearmanr(a, b).statistic)
        d = np.array(b, dtype=float) - np.array(a, dtype=float)
        out["mean_difference"] = float(d.mean())
        if len(a) > 2:
            out["pearson_boot"] = boot(lambda x, y: ss.pearsonr(x, y).statistic)
            out["spearman_boot"] = boot(lambda x, y: ss.spearmanr(x, y).statistic)
            out["mean_difference_boot"] = boot(lambda x, y: np.mean(y - x))
    return out


def main() -> None:
    import scipy
    import sklearn
    import statsmodels

    cases = make_cases()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cases.json").write_text(json.dumps(cases, indent=1) + "\n", encoding="utf-8")
    ref = {
        "generated_by": "scripts/agreement_reference.py",
        "versions": {
            "python": sys.version.split()[0], "scikit-learn": sklearn.__version__,
            "scipy": scipy.__version__, "statsmodels": statsmodels.__version__,
        },
        "results": [reference(c) for c in cases],
    }
    (OUT / "reference.json").write_text(json.dumps(ref, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(ref["versions"]))


if __name__ == "__main__":
    main()
