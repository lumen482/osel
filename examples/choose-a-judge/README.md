# Which of two LLM judge prompts should you trust?

You have two prompts for an LLM judge that marks answers `pass` or `fail`, and people have labelled a sample of the
same answers. You want to know which judge is closer to the people, and whether the gap is bigger than luck.

This example checks each judge against the human labels with `osel agreement`, then compares the two judges answer
by answer with [osel](https://github.com/orridian/osel).

> **The data is synthetic.** `make_data.py` invented 240 answers, their "human" labels and both judges' labels.
> Nobody labelled anything and no model was called. The numbers say nothing about any real judge or prompt.

> **Needs osel 0.1.0a7 or newer.** An older version stops with `invalid choice: 'agreement'`.

## Set up

You need Python 3.10 or newer. No API key.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## First, decide which mistake matters

A judge can let bad answers through, or reject good ones. Decide which is worse for you **before** you look at the
results. In this example the judge guards a release, so the main question is: *which judge catches more of the bad
answers?*

## Run it

**1. Check the first judge, a short prompt.** `--positive fail` says that a bad answer is what we are looking for.

```bash
osel agreement human.jsonl judge_short.jsonl --reference a --positive fail
```

```text
Agreement: human (A) vs judge_short (B)
Items: 240 labelled by both (0 only in A, 0 only in B)
Kind: categorical (2 labels)

  Raw agreement            0.842 (202/240)  95% CI [0.790, 0.882] Wilson
  Cohen's kappa            +0.617  95% CI [0.507, 0.721]
  PABAK                    +0.683   prevalence index -0.425, bias index +0.092 (positive = 'fail')
  Positive agreement       0.725   negative agreement 0.889

Confusion matrix (rows: A, columns: B)
        fail pass
  fail    50   30
  pass     8  152

judge_short judged against reference human (positive = 'fail')
  Sensitivity              0.625 (50/80)  95% CI [0.515, 0.723] Wilson
  Specificity              0.950 (152/160)  95% CI [0.904, 0.974] Wilson
  PPV (precision)          0.862 (50/58)  95% CI [0.751, 0.928] Wilson
  NPV                      0.835 (152/182)  95% CI [0.774, 0.882] Wilson
```

Read two lines first. **Sensitivity** is the share of bad answers the judge caught: 50 of 80. **Specificity** is the
share of good answers it left alone: 152 of 160.

**2. Check the second judge, a detailed rubric.**

```bash
osel agreement human.jsonl judge_rubric.jsonl --reference a --positive fail
```

```text
Agreement: human (A) vs judge_rubric (B)
Items: 240 labelled by both (0 only in A, 0 only in B)
Kind: categorical (2 labels)

  Raw agreement            0.850 (204/240)  95% CI [0.799, 0.890] Wilson
  Cohen's kappa            +0.671  95% CI [0.568, 0.756]
  PABAK                    +0.700   prevalence index -0.300, bias index -0.033 (positive = 'fail')
  Positive agreement       0.786   negative agreement 0.885

Confusion matrix (rows: A, columns: B)
        fail pass
  fail    66   14
  pass    22  138

judge_rubric judged against reference human (positive = 'fail')
  Sensitivity              0.825 (66/80)  95% CI [0.727, 0.893] Wilson
  Specificity              0.863 (138/160)  95% CI [0.801, 0.907] Wilson
  PPV (precision)          0.750 (66/88)  95% CI [0.650, 0.829] Wilson
  NPV                      0.908 (138/152)  95% CI [0.851, 0.944] Wilson
```

Overall agreement is almost the same, 84% and 85%. But the rubric judge caught 66 of 80 bad answers, and wrongly
failed 22 good ones instead of 8.

**3. Answer the main question.** Compare the judges on the 80 answers that people failed:

```bash
python compare_judges.py human.jsonl judge_short.jsonl judge_rubric.jsonl --only fail
```

```text
baseline = judge_short.jsonl, current = judge_rubric.jsonl
score = share of answers where the judge gave the human label
Compare baseline 20261223T014721Z-65bcde50  ->  current 20261223T014721Z-ee933f43

  metric            baseline   current     delta      n             paired 95% CI  result
  exact_match         0.6250    0.8250   +0.2000     80          [0.0833, 0.3109]  IMPROVED
  exact_match: exact paired interval (Newcombe score); flips 4 worse, 20 better; McNemar exact p = 0.001544
```

On 20 bad answers only the rubric judge was right; on 4 only the short one was. The interval, 8 to 31 points, is
above 0. **For catching bad answers, the rubric judge is better on this sample, by more than luck explains.**

**4. See what it costs.** The same comparison on the answers that people passed:

```bash
python compare_judges.py human.jsonl judge_short.jsonl judge_rubric.jsonl --only pass
```

```text
baseline = judge_short.jsonl, current = judge_rubric.jsonl
score = share of answers where the judge gave the human label
Compare baseline 20261223T014722Z-d43b11d5  ->  current 20261223T014722Z-338b06aa

  metric            baseline   current     delta      n             paired 95% CI  result
  exact_match         0.9500    0.8625   -0.0875    160        [-0.1473, -0.0333]  DEGRADED
  exact_match: exact paired interval (Newcombe score); flips 17 worse, 3 better; McNemar exact p = 0.002577
```

The rubric judge is clearly worse here: it rejects more good answers. If those mistakes cost you more, choose the
short prompt.

**5. Why not just compare overall?**

```bash
python compare_judges.py human.jsonl judge_short.jsonl judge_rubric.jsonl
```

```text
baseline = judge_short.jsonl, current = judge_rubric.jsonl
score = share of answers where the judge gave the human label
Compare baseline 20261223T014723Z-0e11b095  ->  current 20261223T014723Z-293799b9

  metric            baseline   current     delta      n             paired 95% CI  result
  exact_match         0.8417    0.8500   +0.0083    240         [-0.0470, 0.0638]  IMPROVED (CI includes 0)
  exact_match: exact paired interval (Newcombe score); flips 21 worse, 23 better; McNemar exact p = 0.8804
```

The interval includes 0, so there is no clear difference in overall accuracy. That does **not** mean the judges are
the same: steps 3 and 4 show that they make different mistakes, which cancel out in the total.

(Your run IDs will differ.)

## Use your own data

Write three files with one row per answer: `{"id": "answer-001", "label": "fail"}`. Use the same IDs and the same
label words in all three. Then run the commands above with your file names. If a judge gave no label for some
answers, `compare_judges.py` stops and shows the IDs. Label them again, or remove those answers from all files. It also
stops if a judge uses a label that the people never used, such as `Fail` instead of `fail`.

## Limits

- **Use labels that you did not use to write the prompts.** A prompt tuned on these answers will look better here
  than on new ones.
- The result is about answers like the ones in your sample. Pick them at random from what the judge will really see.
- People make mistakes too. "Better" here means closer to these human labels.
- Steps 3 to 5 are three comparisons, and each extra one is another chance to be fooled by luck. Let the one you
  chose in advance decide.
- With few bad answers, step 3 can only find a large gap. Label more bad answers, not just more answers.
- Each judge ran once. A judge can give a different label the next time you ask.

## Read more

[Is your LLM judge reliable?](https://orridian.github.io/osel/docs/judge-agreement/) ·
[What the interval means](https://orridian.github.io/osel/docs/statistics/#what-the-intervals-mean-and-what-they-dont)

Check the example itself with `python -m pytest`. MIT license.
