# Fail pytest only when your LLM app really got worse

Your pytest suite scores an LLM app, and a few answers flip every time you change a prompt or a model. If every
wrong answer fails the build it is always red, and if you only check the average you cannot tell a real drop from
luck.

Here each test **records** a score, and one last test compares all the scores with a saved baseline, case by case,
using [osel](https://github.com/orridian/osel). It fails only when the drop is larger than luck explains.

> **The data is synthetic.** `make_data.py` invented the 120 questions and the answers of "v1", "v2" and "v3". No
> model was called, and the numbers say nothing about any real app.

## Set up

You need Python 3.10 or newer. No API key.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run it

**1. Save the scores of the current version as the baseline.** `baseline.json` is already in this folder; this
recreates it.

```bash
python -m pytest -q --app-version v1 --record-baseline
```

```text
============================ osel regression gate =============================
Recorded 120 scores for v1 in baseline.json, average 0.8000.
140 passed in 1.35s
```

Check that the average is what you expect. The baseline is saved only if every case has a number as its score
and the scores are not all 0.

**2. Test version 2.** Its average is lower, 77.5% against 80%, but the run passes (exit code 0):

```bash
python -m pytest -q --app-version v2
```

```text
============================ osel regression gate =============================
Compare baseline 20261223T014615Z-562c80e0  ->  current 20261223T014619Z-c3d6f2cc

  metric            baseline   current     delta      n             paired 95% CI  result
  score               0.8000    0.7750   -0.0250    120         [-0.0880, 0.0372]  DEGRADED (CI includes 0)
  score: exact paired interval (Newcombe score); flips 8 worse, 5 better; McNemar exact p = 0.5811
140 passed in 1.18s
```

Eight cases got worse and five got better. A split like that is common when nothing really changed. The interval
goes from 8.8 points worse to 3.7 points better, so these cases cannot tell the versions apart. That is **not**
proof that v2 is as good as v1.

**3. Test version 3.** This time the run fails (exit code 1):

```bash
python -m pytest -q --app-version v3
```

```text
___________________________ test_no_real_regression ___________________________
score: mean degraded by 0.125 (allowed 0)
============================ osel regression gate =============================
Compare baseline 20261223T014615Z-562c80e0  ->  current 20261223T014621Z-2bce7e92

  metric            baseline   current     delta      n             paired 95% CI  result
  score               0.8000    0.6750   -0.1250    120        [-0.1987, -0.0514]  DEGRADED
  score: exact paired interval (Newcombe score); flips 18 worse, 3 better; McNemar exact p = 0.00149
...
1 failed, 139 passed in 1.03s
```

Eighteen cases got worse and only three got better. The whole interval is below 0.

**In CI, test the new version, not the baseline.** Without `--app-version`, pytest tests `CURRENT_VERSION` from
`conftest.py`, the version under development (here v2). `.github/workflows/tests.yml` does that on every pull
request. If it tested v1, it would compare the baseline with itself and always pass. So when v2 is released and
becomes the new baseline, raise `CURRENT_VERSION` to v3.

(The blocks leave out pytest's progress dots. Your run IDs and times will differ.)

## Use it with your own tests

1. Copy `regression_gate.py` and `conftest.py` to your project's root folder, **not** into `tests/`: if `tests/` has
   an `__init__.py`, pytest will not find them there. If you already have a `conftest.py`, add the code to it.
2. Tell pytest to look in the root folder. If you have no pytest settings yet, copy `pytest.ini`. If they are in
   `pyproject.toml`, do not copy it, because pytest would then ignore your settings there. Add
   `pythonpath = ["."]` under `[tool.pytest.ini_options]` instead.
3. Give each case an `id`, a `question` and an `expected` answer, as in `cases.jsonl`. The gate uses all three to
   notice edited cases. If yours have other names, change them in `build_run` in `regression_gate.py`.
4. In your scoring test, ask for the `scores` fixture and write `scores[case_id] = score` instead of
   `assert score`. Use 1 and 0 for pass and fail, or any number where higher is better. Keep plain `assert` for
   things that must never happen.
5. Copy `tests/test_no_real_regression.py` into your tests folder. Leave out `support_bot.py`: your tests call your own
   app. `--app-version` exists because this example replays recorded answers. If your tests call the code in the
   current branch, the version is only a name.
6. Record a baseline on your main branch and commit it.

**Record one score per case.** If a second test scores the same case, that test and the gate both fail. Otherwise the
second score would silently replace the first. If you check several things, choose one:

- Combine them in one test, for example `scores[case_id] = 1 if right and polite else 0`, or an average.
- Give each score its own gate. For a "tone" score, add a `tone_scores` fixture to `conftest.py` that also returns
  `Scores()`. Copy `test_no_real_regression.py` to `test_no_real_regression_tone.py`. In the copy, rename the test to
  `test_no_real_regression_tone`, use `tone_scores` instead of `scores`, and give `BASELINE` and `CURRENT` new file
  names. Every extra gate is another chance to fail by luck.

If your lowest possible score is not 0, for example on a 1-5 scale, change `worst` in `regression_gate.py`.

**If you change a case or how you score**, record a new baseline. For edited cases osel notices and the gate says
so. For scoring changes it cannot notice, so raise `version` in `regression_gate.py`.

## Limits

- **Passing means "no clear drop", not "no drop".** To see how large a drop your cases can catch, run
  `osel power --from-runs baseline.json runs/current.json`. After step 2 it says 8.5 points, for a test that
  catches such a drop 80% of the time. (`osel power` needs pass/fail scores.)
- **The gate runs only with the whole suite.** With `-k`, or with a single test file, it may be left out. pytest then
  passes, and the summary says "The regression gate did not run".
- After a failed gate, `pytest --lf` runs only the gate, with no scores, so it fails again even if you fixed the
  problem. Run the whole suite.
- **Use at least 30 cases, and preferably many more.** With pass/fail scores and fewer than 5 passing cases in the
  baseline, the gate can pass even if every one of them breaks. With 30 cases, even if no case gets better, it fails
  only from 5 broken cases on: a drop of 16.7 points.
- **Review changes to `baseline.json` like code.** A pull request that replaces the baseline also changes what counts
  as a regression.
- **Do not refresh the baseline after every merge.** Several small drops, each too small to notice, can add up.
  Refresh it when you mean to.
- The gate will sometimes fail by luck: with pass/fail scores, up to roughly 1 run in 40 when
  nothing changed. That number does not hold for graded scores such as 0.7. Their interval is approximate and can be
  too narrow with few cases, so use more cases.
- One run per version does not measure how much your model varies between identical runs.
- Cases are treated as independent. Near-copies of one question make the result look more certain than it is.
- Run the suite in one process. With `pytest-xdist`, the workers do not share scores. The gate then fails
  because cases are missing, unless one worker happened to run them all, and its report is not shown.

## Read more

[Python API](https://orridian.github.io/osel/docs/api/) ·
[What the interval means](https://orridian.github.io/osel/docs/statistics/#what-the-intervals-mean-and-what-they-dont) ·
[CI integration](https://orridian.github.io/osel/docs/ci-integration/)

Works with osel 0.1.0a6 and newer. MIT license.
