# How many eval questions do you need? Plan it before you pay

Running a big eval costs money, and running a small one often ends in "can't tell". A cheap pilot run can tell you
roughly how many questions you need before you pay for the rest.

This example uses `osel power` from [osel](https://github.com/orridian/osel) on a 40-question pilot, writes down a
plan, and then applies that plan to the full run.

> **The data is synthetic.** `make_data.py` invented the questions and both prompts' answers. No model was called,
> and the numbers say nothing about any real prompt.

## Set up

You need Python 3.10 or newer. No API key.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Run it

**1. Score the pilot.** Both prompts answered the same 40 questions.

```bash
osel eval run pilot/prompt_v1.yaml -o runs/pilot_v1.json
osel eval run pilot/prompt_v2.yaml -o runs/pilot_v2.json
```

```bash
osel compare runs/pilot_v1.json runs/pilot_v2.json --paired-method auto
```

```text
Compare baseline 20261223T014512Z-0b1f9104  ->  current 20261223T014513Z-02f5b735

  metric            baseline   current     delta      n             paired 95% CI  result
  exact_match         0.7000    0.8000   +0.1000     40         [-0.0453, 0.2430]  IMPROVED (CI includes 0)
  exact_match: exact paired interval (Newcombe score); flips 2 worse, 6 better; McNemar exact p = 0.2891
```

Prompt v2 looks 10 points better, but the interval includes 0. Forty questions cannot settle it.

**2. Ask what 40 questions could ever show.**

```bash
osel power --from-runs runs/pilot_v1.json runs/pilot_v2.json
```

```text
With 40 questions and 20.0% disagreement, the exact McNemar test detects a gap of 19.5 points or more with 80% power (alpha=0.05). Smaller true gaps will often look like ties.
(Estimated from runs: metric exact_match, 8 of 40 questions differ; observed gap +10.0 points.)
```

A real improvement below about 20 points would often be missed.

**3. Ask how many questions you need.** First choose the smallest gap that would change your decision. Here it is
5 points. **Do not use the 10 points from the pilot**: a gap measured on 40 questions is mostly noise, and planning
with it would give you far too few questions.

```bash
osel power --from-runs runs/pilot_v1.json runs/pilot_v2.json --gap 0.05
```

```text
To detect a 5.0-point gap at 20.0% disagreement with 80% power (alpha=0.05), you need about 658 paired questions.
(Estimated from runs: metric exact_match, 8 of 40 questions differ; observed gap +10.0 points.)
```

**4. Write the plan down.** What `osel power` needs from the pilot is how often the two prompts disagree, and 40
questions measure that only roughly. `plan.py` shows the range, then saves the plan:

```bash
python plan.py --gap 0.05 --questions 700
```

```text
Pilot: the prompts disagreed on 8 of 40 questions (20.0%).
That is a small sample: rates from 10.5% to 34.8% fit it (95% interval).

Questions needed to find a 5-point gap 80% of the time:
  low    10.5% disagreement     352 questions
  pilot  20.0% disagreement     658 questions
  high   34.8% disagreement    1125 questions

Saved plan.json: run 700 new questions, then switch to v2 only if its paired 95% interval is entirely above 0; otherwise keep v1.
```

To get the cost, multiply the number of questions by your cost per answer, **and by two**: both prompts answer every
question. In this example we accept 700, a little above the pilot's
estimate, knowing that it could turn out to be too few.

**5. Run the full eval** on 700 new questions:

```bash
osel eval run full/prompt_v1.yaml -o runs/full_v1.json
osel eval run full/prompt_v2.yaml -o runs/full_v2.json
```

**6. Check that the plan held.** The prompts disagreed on 19.4% of the questions, close to the pilot's 20%, so 700
questions were enough to look for a 5-point gap:

```bash
osel power --from-runs runs/full_v1.json runs/full_v2.json
```

```text
With 700 questions and 19.4% disagreement, the exact McNemar test detects a gap of 4.8 points or more with 80% power (alpha=0.05). Smaller true gaps will often look like ties.
(Estimated from runs: metric exact_match, 136 of 700 questions differ; observed gap +5.7 points.)
```

If your prompts disagree more often than you planned for, still apply the rule in step 7, and accept that a real
5-point gap was more likely to be missed. Do not add questions now.

**7. Apply the rule you wrote down.**

```bash
python decide.py runs/full_v1.json runs/full_v2.json
```

```text
Old: full-prompt-v1 (72.0% right). New: full-prompt-v2 (77.7% right).
Planned: 700 questions. Answered by both prompts: 700.
Rule: switch to v2 only if its paired 95% interval is entirely above 0; otherwise keep v1.
Measured: +5.7 points, 95% interval +2.5 to +9.0.
DECISION: switch to v2.
Note: the gain may be smaller than 5 points; the interval includes such values.
```

The first line names the two runs, so you can see that they are in the right order: old first, then new.

Had the interval included 0, the decision would be to keep v1. That would mean "no clear gain", not "the prompts are
equally good". `decide.py` also refuses a run that does not have the planned number of questions.

(Your run IDs will differ.)

## Use your own data

Replace the files in `pilot/` and `full/`. `questions.jsonl` needs `id`, `input` and `reference` (the right answer);
each answers file needs `id` and `output`. If an exact match is too strict for your task, choose another 0/1 metric
in the YAML files and change `METRIC` in `plan.py`.

## Limits

- `osel power` works for pass/fail scores only.
- **Do not add questions until the result looks good.** Checking again and again finds "wins" that are luck. Run the
  number you planned, once.
- Use new questions for the full run. Reusing the pilot questions brings the pilot's luck with them.
- 80% power means that a real gap of the planned size is still missed about 1 time in 5.
- An interval above 0 shows that v2 is better on questions like these. It does not show that the gain is 5 points.
- Questions are treated as independent. Near-copies count for less than they seem to.

## Read more

[How many eval questions do I need?](https://orridian.github.io/osel/docs/power/) ·
[Benchmark power table](https://orridian.github.io/osel/docs/benchmark-power/) ·
[What the interval means](https://orridian.github.io/osel/docs/statistics/#what-the-intervals-mean-and-what-they-dont)

Check the example itself with `python -m pytest`. Works with osel 0.1.0a6 and newer. MIT license.
