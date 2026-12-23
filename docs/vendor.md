---
title: "McNemar test and paired intervals for evals in one Python file"
description: "Copy one standard-library Python file to compare two systems on the same questions: exact McNemar, Newcombe interval, paired bootstrap, Holm and power."
---

# Copy one file instead of adding a dependency

Many evaluation projects want osel's paired statistics but not another dependency. For them
osel ships a reference implementation as **one file**:
[`vendor/osel_paired.py`](https://github.com/orridian/osel/blob/main/vendor/osel_paired.py)
([raw](https://raw.githubusercontent.com/orridian/osel/main/vendor/osel_paired.py)).

- Python 3.9 or newer, standard library only, MIT licensed (the licence text is in the file).
- About 400 lines, no configuration, no I/O.
- Keep the two-line header: it says where the file came from and where to find updates.
  `osel_paired.VERSION` tells you which version you copied.

## Usage

Put the file next to your code and pass each system's per-question pass/fail scores, keyed by
question id:

```python
import random

from osel_paired import compare_paired

rng = random.Random(0)  # stand-in for your two systems' per-question pass/fail results
old = {f"q{i}": int(rng.random() < 0.60) for i in range(500)}
new = {q: 1 if rng.random() < 0.10 else (0 if rng.random() < 0.04 else s) for q, s in old.items()}

r = compare_paired(old, new)
print(f"n={r.n}  old={r.acc_a:.3f}  new={r.acc_b:.3f}  diff={r.diff:+.3f}")
print(f"95% interval [{r.low:+.3f}, {r.high:+.3f}]  b={r.b} c={r.c}  McNemar p={r.p:.4f}")
```

Output:

```text
n=500  old=0.578  new=0.590  diff=+0.012
95% interval [-0.012, +0.036]  b=15 c=21  McNemar p=0.4050
```

A 1.2-point gain on 500 questions: the interval includes zero, so this result does not show
that `new` is better. `b` counts questions only `old` got right; `c` counts questions only `new`
got right. The test suite checks that this example still prints these lines.

## What is in the file

| Function | What it does |
|---|---|
| `compare_paired(a, b)` | Pass/fail comparison of `b` against `a`: `n`, `acc_a`, `acc_b`, `diff` (= `acc_b - acc_a`), Newcombe interval `low`/`high`, discordant counts `b`/`c`, exact McNemar `p` |
| `align(a, b)` | Pairs two `{id: score}` dicts by id. Raises an error if any id appears on only one side (`allow_partial=True` keeps the shared ids) |
| `paired_bootstrap(a, b, seed=0)` | Continuous per-question scores: seeded percentile-bootstrap interval for the mean difference `b - a` |
| `mcnemar_exact(b, c)` | Exact two-sided McNemar p-value |
| `newcombe_paired_interval(both, b, c, neither)` | Newcombe (1998) method 10 interval for a paired difference of proportions |
| `wilson(k, n)` | Wilson score interval for one proportion |
| `holm(pvalues)` | Holm step-down adjusted p-values, in input order |
| `mcnemar_power(n, p_disc, delta)` / `min_detectable_difference(n, p_disc)` | Exact power of the McNemar test; see [Power](power.md) |

## Same numbers as osel

`tests/test_vendor_paired.py` checks that every function gives exactly the same result as osel
(`==`, not approximately) on thousands of seeded random tables:

- `compare_paired` gives the same numbers as `osel compare --paired-method auto`, with `a` as
  the baseline and `b` as the current run.
- `holm` gives the same numbers as `osel check --p-adjust holm`.
- `paired_bootstrap` gives the same numbers bit for bit as osel's paired bootstrap. It sorts
  ids, resamples with `random.Random(seed).choices` and averages with `math.fsum`, as osel does.
  `osel compare` seeds the *i*-th metric with `seed + i`, so pass that seed to reproduce a
  particular metric.
- `mcnemar_power` and `min_detectable_difference` give the same numbers as `osel power`.

The file is stricter than `osel compare` in two places. It refuses empty inputs, and by default
it refuses id sets that do not match. `osel compare` instead compares the shared examples and
reports how many there were. Use `allow_partial=True` to work the same way.

Methods and assumptions are explained in [Comparing runs & statistics](statistics.md).
