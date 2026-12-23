"""Regenerate the workshop exercise notebooks and their solutions from one source.

Usage (from the repository root, with nbformat installed):

    python workshop/tools/build_notebooks.py            # writes workshop/exercises/*.ipynb
    python workshop/tools/build_notebooks.py OUT_DIR

The notebooks are written without outputs. Execute them before committing, for example:

    jupyter nbconvert --to notebook --execute --inplace workshop/exercises/*.ipynb

Each exercise notebook and its solution share every cell except the TODO cells, so edit the
text here rather than in the .ipynb files.
"""
import sys
from pathlib import Path

import nbformat as nbf

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "exercises"
COLAB = "https://colab.research.google.com/github/orridian/osel/blob/main/workshop/exercises/"

SETUP = '''# Setup: installs osel if needed. Run this cell first (takes ~20 s in Colab).
import subprocess
import sys


def _osel_ready():
    code = ("import osel, osel.stats as s; "
            "assert hasattr(s, 'mcnemar_power') and hasattr(osel, 'import_lm_eval')")
    return subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0

if not _osel_ready():
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--pre", "--upgrade", "osel"], check=True)
if not _osel_ready():
    # The PyPI release predates `osel power`: install the current code from GitHub instead.
    subprocess.run([sys.executable, "-m", "pip", "install", "-q",
                    "git+https://github.com/orridian/osel"], check=True)

import osel

print("osel", osel.__version__, "ready")'''

HELPERS = '''import json
import os
import shlex
from pathlib import Path

from osel import stats

# Work in a folder of our own, so the files are easy to find and delete afterwards.
if "START_DIR" not in globals():
    START_DIR = Path.cwd()
WORK = START_DIR / "osel-workshop" / "{name}"
WORK.mkdir(parents=True, exist_ok=True)
os.chdir(WORK)

def osel_cli(cmdline):
    """Run `osel <cmdline>` as you would in a terminal; print its output and exit code."""
    print("$ osel " + cmdline)
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-m", "osel", *shlex.split(cmdline)],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    print((r.stdout + r.stderr).rstrip())
    print(f"[exit code {{r.returncode}}]")
    return r.returncode

def write_jsonl(path, rows):
    Path(path).write_text("".join(json.dumps(r) + "\\n" for r in rows), encoding="utf-8")

print("working in ./osel-workshop/{name}")'''

ARITH_DATA = '''import random

N = 300
rng = random.Random(2026)
questions = []
for i in range(N):
    x, y = rng.randint(10, 99), rng.randint(10, 99)
    questions.append({"id": f"q{i:03d}", "input": f"What is {x} + {y}?", "reference": str(x + y)})

def pattern(both, only_first, only_second, neither, seed):
    """Two 0/1 correctness lists with an exact 2x2 table, in shuffled order."""
    cells = [(1, 1)] * both + [(1, 0)] * only_first + [(0, 1)] * only_second + [(0, 0)] * neither
    random.Random(seed).shuffle(cells)
    return [c[0] for c in cells], [c[1] for c in cells]

def answers(correct, seed):
    """Simulated model answers: the right sum when correct, a near miss otherwise."""
    r = random.Random(seed)
    return [{"id": q["id"], "output": q["reference"] if ok
             else str(int(q["reference"]) + r.choice([-10, -1, 1, 10]))}
            for q, ok in zip(questions, correct, strict=True)]

# Model A: 210/300 right. Model B: 228/300 right, and it disagrees with A on only 24 questions.
a_ok, b_ok = pattern(both=207, only_first=3, only_second=21, neither=69, seed=1)

# Model C: also 228/300 right, but it disagrees with A on 90 questions.
r = random.Random(3)
a_right = [i for i, ok in enumerate(a_ok) if ok]
a_wrong = [i for i, ok in enumerate(a_ok) if not ok]
flip = set(r.sample(a_right, 36)) | set(r.sample(a_wrong, 54))
c_ok = [1 - ok if i in flip else ok for i, ok in enumerate(a_ok)]

write_jsonl("data.jsonl", questions)
for name, ok, seed in [("a", a_ok, 11), ("b", b_ok, 12), ("c", c_ok, 13)]:
    write_jsonl(f"predictions_{name}.jsonl", answers(ok, seed))
    Path(f"model_{name}.yaml").write_text(
        f"name: model-{name}\\ndataset: data.jsonl\\npredictions: predictions_{name}.jsonl\\n"
        "metrics: [exact_match]\\nseed: 0\\n", encoding="utf-8")
print("wrote data.jsonl, predictions_{a,b,c}.jsonl, model_{a,b,c}.yaml")
print("accuracy  A:", sum(a_ok) / N, " B:", sum(b_ok) / N, " C:", sum(c_ok) / N)'''


def colab_badge(fname):
    return f"[Open in Colab]({COLAB}{fname})"


# ---------------------------------------------------------------- notebook 1
def nb1():
    return [
        ("md", """# Exercise 1: Is model B really better than model A?

*OSEL workshop, part 1 of 3 (about 20 minutes).* {badge}

You have a 300-question benchmark. **Model A** scores **70.0%**, **model B** scores **76.0%**.
Your manager asks: *should we switch to B?*

In this exercise you will:

1. Run both models through `osel eval run` and look at each score with its own interval (the
   **unpaired** view).
2. Compare the two runs **question by question** with `osel compare --paired-method auto` (the
   **paired** view) and read the flipped questions, the paired interval and the McNemar p-value.
3. Count the flipped questions yourself, so the numbers are not magic.
4. Meet **model C**: the same 76.0% as B, but a very different verdict.

The models are simulated: their answers are generated in the next cells so everyone sees the same
numbers and nothing needs a network connection or an API key.

Cells marked **TODO** are yours. Everything else just runs."""),
        ("code", SETUP),
        ("code", HELPERS.format(name="ex1")),
        ("md", """## 1. The benchmark and the two models

300 two-digit addition questions. Each simulated model answers some of them correctly. Run the
cell; you do not need to read it closely."""),
        ("code", ARITH_DATA),
        ("md", """## 2. Score each model

`osel eval run` scores a predictions file against the dataset and saves a **run record**
(a JSON file with every per-question score, the dataset's fingerprint and the environment)."""),
        ("code", 'osel_cli("eval run model_a.yaml -o a.json")\nosel_cli("eval run model_b.yaml -o b.json")'),
        ("md", """## 3. The unpaired view: two separate intervals

A common first instinct is to put a 95% interval around each accuracy and see whether they
overlap. Below are Wilson intervals for each model, computed with `osel.stats.wilson`."""),
        ("code", '''ka, kb = sum(a_ok), sum(b_ok)
ia, ib = stats.wilson(ka, N), stats.wilson(kb, N)
print(f"A: {ka}/{N} = {ka/N:.3f}   95% CI [{ia.low:.3f}, {ia.high:.3f}]")
print(f"B: {kb}/{N} = {kb/N:.3f}   95% CI [{ib.low:.3f}, {ib.high:.3f}]")
print("intervals overlap:", ia.high >= ib.low)'''),
        ("md", """An **unpaired** interval for the difference treats A and B as if they had been tested on two
*different* random sets of 300 questions (normal approximation):"""),
        ("code", '''import math

pa, pb = ka / N, kb / N
se_unpaired = math.sqrt(pa * (1 - pa) / N + pb * (1 - pb) / N)
print(f"difference B - A = {pb - pa:+.3f}")
print(f"unpaired 95% CI   [{pb - pa - 1.96 * se_unpaired:+.3f}, {pb - pa + 1.96 * se_unpaired:+.3f}]")'''),
        ("todo",
         '''# TODO: Based only on the unpaired view, would you tell your manager B is better?
# Replace None with True or False.
unpaired_says_b_is_better = None
print("Your answer:", unpaired_says_b_is_better)''',
         '''# The unpaired 95% interval for the difference includes 0, and the two Wilson intervals
# overlap, so the unpaired view cannot tell A and B apart.
unpaired_says_b_is_better = False
print("Your answer:", unpaired_says_b_is_better)'''),
        ("md", """## 4. The paired view: same questions, compared one by one

Both models answered **the same** 300 questions. Most questions are easy for both or hard for
both; they cancel out. Only the questions where the two models **disagree** tell you which one is
better. `osel compare --paired-method auto` uses this: for pass/fail metrics it reports the flipped
questions, an exact paired interval (Newcombe) and an exact McNemar p-value."""),
        ("code", 'osel_cli("compare a.json b.json --paired-method auto")'),
        ("todo",
         '''# TODO: read these from the output above.
worse = None      # questions A got right and B got wrong ("flips ... worse")
better = None     # questions A got wrong and B got right ("flips ... better")
p_value = None    # McNemar exact p
print("worse:", worse, " better:", better, " p:", p_value)''',
         '''worse = 3         # A right, B wrong
better = 21       # A wrong, B right
p_value = 0.0003  # McNemar exact p (0.000277, rounded)
print("worse:", worse, " better:", better, " p:", p_value)
# Of the 24 questions where the models disagree, B wins 21. If A and B were equally good,
# each disagreement would be a coin flip; a split at least this lopsided (in either direction)
# happens about 3 times in 10,000. The paired 95% interval [+0.028, +0.093] excludes 0.'''),
        ("md", """**Discuss with your neighbour:** the accuracies did not change between section 3 and section 4.
Why did the verdict change?"""),
        ("md", """## 5. Count the flips yourself

The run records store every per-question score. Load them with `osel.load_run` and build the
2x2 table yourself."""),
        ("todo",
         '''run_a, run_b = osel.load_run("a.json"), osel.load_run("b.json")
score_a = {e["id"]: e["scores"]["exact_match"] for e in run_a.examples}
score_b = {e["id"]: e["scores"]["exact_match"] for e in run_b.examples}

# TODO: count the questions where A is right and B is wrong (b), and A wrong, B right (c).
b = None
c = None
print("b =", b, " c =", c)''',
         '''run_a, run_b = osel.load_run("a.json"), osel.load_run("b.json")
score_a = {e["id"]: e["scores"]["exact_match"] for e in run_a.examples}
score_b = {e["id"]: e["scores"]["exact_match"] for e in run_b.examples}

b = sum(1 for q in score_a if score_a[q] == 1 and score_b[q] == 0)
c = sum(1 for q in score_a if score_a[q] == 0 and score_b[q] == 1)
print("b =", b, " c =", c)'''),
        ("md", """Check your counts: `stats.paired_binary` is the function `osel compare` uses."""),
        ("code", '''ids = sorted(score_a)
pb_ab = stats.paired_binary([score_a[q] for q in ids], [score_b[q] for q in ids])
print(f"b = {pb_ab.discordant_b}, c = {pb_ab.discordant_c}, McNemar p = {pb_ab.mcnemar_p:.6f}")
print(f"paired 95% CI [{pb_ab.interval.low:+.4f}, {pb_ab.interval.high:+.4f}]")'''),
        ("md", """## 6. Model C: same score, different story

Model C also scores 76.0%, exactly like B. Compare it with A."""),
        ("code", 'osel_cli("eval run model_c.yaml -o c.json --quiet")\nosel_cli("compare a.json c.json --paired-method auto")'),
        ("todo",
         '''# TODO: Does the comparison show that C is better than A? (True / False)
c_is_shown_better = None
# TODO: in one sentence, why is the A-vs-C verdict different from A-vs-B?
why = ""
print(c_is_shown_better, "|", why)''',
         '''c_is_shown_better = False
why = ("C disagrees with A on 90 questions (36 worse, 54 better), not 24, so the same "
       "6-point gap is much noisier: McNemar p = 0.073 and the paired interval includes 0.")
print(c_is_shown_better, "|", why)'''),
        ("md", """## Takeaways

- Two models scored on the **same questions** must be compared **paired**. Overlapping
  per-model intervals do not show the models are equal.
- The evidence lives in the **flipped questions**: how many there are and how lopsided the split is.
- The **same accuracy gap** can be convincing (A vs B: 3 vs 21 flips) or inconclusive (A vs C:
  36 vs 54 flips). The headline numbers alone cannot tell you which.
- "Inconclusive" means *this data cannot tell*, not *the models are equal*.

Next: **Exercise 2** asks how many questions you need before you start."""),
    ]


# ---------------------------------------------------------------- notebook 2
def nb2():
    return [
        ("md", """# Exercise 2: How many questions do I need?

*OSEL workshop, part 2 of 3 (about 15 minutes).* {badge}

In Exercise 1 the same 6-point gap was clear for A vs B and inconclusive for A vs C. The
difference was the **disagreement rate**: the fraction of questions where the two systems differ.

`osel power` answers the planning question to ask *before* you compare: with **N** questions and
disagreement rate **R**, how large must a pass/fail gap be for the exact McNemar test to detect
it reliably (80% of the time, at the 5% level)?

You will:

1. Predict, then check, the smallest detectable gap for a few benchmark sizes.
2. Turn the question around: how many questions does a 3-point gap need?
3. Measure **R** from two real runs with `--from-runs`.
4. Confirm the exact power calculation by simulation."""),
        ("code", SETUP),
        ("code", HELPERS.format(name="ex2")),
        ("md", """## 1. How small a gap can 300 questions resolve?

In Exercise 1, A and B disagreed on 24 of 300 questions (R = 8%); A and C on 90 of 300 (R = 30%)."""),
        ("todo",
         '''# TODO (predict first!): the smallest gap, in accuracy points, that 300 questions detect
# with 80% power when R = 8%, and when R = 30%. Write your guesses, then run the next cell.
guess_r08 = None
guess_r30 = None
print("guesses:", guess_r08, guess_r30)''',
         '''guess_r08 = 4    # any guess is fine; the point is to compare it with the answer
guess_r30 = 6
print("guesses:", guess_r08, guess_r30)'''),
        ("code", 'osel_cli("power --questions 300 --disagreement 0.08")\nosel_cli("power --questions 300 --disagreement 0.30")'),
        ("md", """With R = 30% the smallest reliably detectable gap is larger than A vs C's 6 points, which
is why that comparison came out inconclusive. Its exact power is easy to compute:"""),
        ("code", '''p = stats.mcnemar_power(300, 0.30, 0.06)
print(f"power to detect a true 6-point gap, N=300, R=30%: {p:.2f}")'''),
        ("md", """## 2. The size of the benchmark

The same question for familiar benchmark sizes, at R = 15% (a typical rate between two similar
models). `stats.min_detectable_difference` is what `osel power --questions` prints."""),
        ("code", '''for n in [50, 100, 164, 300, 500, 1000, 2000, 5000]:
    mdd = stats.min_detectable_difference(n, 0.15)
    gap = "none: too few disagreements" if mdd == float("inf") else f"{100 * mdd:4.1f} points"
    print(f"N = {n:5d}   smallest detectable gap = {gap}")'''),
        ("md", """164 is the size of HumanEval. With 50 questions, at R = 15% there are only about 7 disagreements:
no gap at all is detected with 80% power. Notice how slowly the gap shrinks: four times the
questions roughly halves it (500 to 2000)."""),
        ("md", """## 3. Planning: how many questions for a 3-point gap?

Your team only cares about improvements of **3 points or more**. Two candidate prompts disagree
on roughly 10% of questions."""),
        ("todo",
         '''# TODO: use osel power with --gap and --disagreement to find how many questions you need
# (80% power, alpha 0.05). Then try R = 0.20. Replace the ... below.
# osel_cli("power --gap ... --disagreement ...")
needed_r10 = None
needed_r20 = None
print(needed_r10, needed_r20)''',
         '''osel_cli("power --gap 0.03 --disagreement 0.10")
osel_cli("power --gap 0.03 --disagreement 0.20")
needed_r10 = NEEDED_R10
needed_r20 = NEEDED_R20
print(needed_r10, needed_r20)
# Doubling the disagreement rate roughly doubles the questions you need.'''),
        ("md", """## 4. Measure R from your own runs

You rarely know R in advance. If you have two runs on the same dataset (for example the old
system and a first draft of the new one), `--from-runs` measures it and uses the number of
shared questions as N. Here we regenerate the Exercise 1 runs."""),
        ("code", ARITH_DATA),
        ("code", '''for m in "abc":
    osel_cli(f"eval run model_{m}.yaml -o {m}.json --quiet")'''),
        ("code", 'osel_cli("power --from-runs a.json b.json")\nosel_cli("power --from-runs a.json c.json")'),
        ("md", """R estimated from one pair of runs is itself noisy, especially on small benchmarks. Treat it as
a rough planning number."""),
        ("md", """## 5. Do not trust the formula: simulate it

`osel power` computes power exactly. Check it the slow way: simulate many benchmarks of 300
questions where the true gap is 6 points and R = 30%, run the exact McNemar test on each, and
count how often p < 0.05."""),
        ("todo",
         '''import random


def one_benchmark(n, r, gap, rng):
    """Return (b, c): questions only A got right, and only B got right."""
    b = c = 0
    for _ in range(n):
        if rng.random() < r:                    # the two systems disagree on this question
            if rng.random() < (1 + gap / r) / 2:
                c += 1                          # B wins it
            else:
                b += 1                          # A wins it
    return b, c

rng = random.Random(0)
TRIALS = 2000
# TODO: simulate TRIALS benchmarks with n=300, r=0.30, gap=0.06 and count how many give
# stats.mcnemar_exact(b, c) < 0.05.
detected = None
if detected is not None:
    print(f"simulated power: {detected / TRIALS:.3f}")
print(f"exact power:     {stats.mcnemar_power(300, 0.30, 0.06):.3f}")''',
         '''import random


def one_benchmark(n, r, gap, rng):
    """Return (b, c): questions only A got right, and only B got right."""
    b = c = 0
    for _ in range(n):
        if rng.random() < r:                    # the two systems disagree on this question
            if rng.random() < (1 + gap / r) / 2:
                c += 1                          # B wins it
            else:
                b += 1                          # A wins it
    return b, c

rng = random.Random(0)
TRIALS = 2000
detected = 0
for _ in range(TRIALS):
    b, c = one_benchmark(300, 0.30, 0.06, rng)
    if stats.mcnemar_exact(b, c) < 0.05:
        detected += 1
print(f"simulated power: {detected / TRIALS:.3f}")
print(f"exact power:     {stats.mcnemar_power(300, 0.30, 0.06):.3f}")
# The two agree to within simulation error (about +/- 0.02 with 2000 trials).'''),
        ("md", """## Takeaways

- Before comparing, ask what gap your benchmark **can** detect. On small benchmarks, real
  improvements of a few points are often missed.
- Two numbers decide it: the number of questions **N** and the disagreement rate **R**.
- To halve the detectable gap you need roughly **four times** the questions.
- A gap below the detectable size that comes out "inconclusive" is expected, not evidence of
  equality.

Next: **Exercise 3** puts this into a CI check that blocks real regressions but not noise."""),
    ]


# ---------------------------------------------------------------- notebook 3
TICKETS = '''import random

LABELS = ["billing", "bug", "account", "feature-request"]
TEMPLATES = {
    "billing": ["I was charged twice this month", "Can I get a refund for my last invoice?",
                "My card was declined at renewal"],
    "bug": ["The export button does nothing", "App crashes when I upload a photo",
            "Search returns an error page"],
    "account": ["I can't reset my password", "How do I change my email address?",
                "Please delete my account"],
    "feature-request": ["Please add a dark mode", "Could you support CSV import?",
                        "I'd like keyboard shortcuts"],
}
N = 400
rng = random.Random(7)
tickets = []
for i in range(N):
    label = LABELS[i % 4]
    tickets.append({"id": f"t{i:03d}", "input": rng.choice(TEMPLATES[label]), "reference": label})

def pattern(both, only_first, only_second, neither, seed):
    cells = [(1, 1)] * both + [(1, 0)] * only_first + [(0, 1)] * only_second + [(0, 0)] * neither
    random.Random(seed).shuffle(cells)
    return [c[0] for c in cells], [c[1] for c in cells]

def labels_for(correct, seed):
    r = random.Random(seed)
    return [{"id": t["id"], "output": t["reference"] if ok
             else r.choice([x for x in LABELS if x != t["reference"]])}
            for t, ok in zip(tickets, correct, strict=True)]

# Prompt v1 (the baseline) gets 328/400 = 82.0% right.
# Prompt v2 "reworded": 324/400 = 81.0%; 16 tickets got worse, 12 got better (noise-sized).
v1_ok, v2_noise_ok = pattern(both=312, only_first=16, only_second=12, neither=60, seed=21)
# Prompt v2 "shortened": 304/400 = 76.0%; 32 worse, 8 better (a real regression).
r = random.Random(22)
right = [i for i, ok in enumerate(v1_ok) if ok]
wrong = [i for i, ok in enumerate(v1_ok) if not ok]
flip = set(r.sample(right, 32)) | set(r.sample(wrong, 8))
v2_bad_ok = [1 - ok if i in flip else ok for i, ok in enumerate(v1_ok)]

write_jsonl("tickets.jsonl", tickets)
for name, ok, seed in [("v1", v1_ok, 31), ("v2_reworded", v2_noise_ok, 32),
                       ("v2_shortened", v2_bad_ok, 33)]:
    write_jsonl(f"predictions_{name}.jsonl", labels_for(ok, seed))
    Path(f"{name}.yaml").write_text(
        f"name: prompt-{name}\\ndataset: tickets.jsonl\\npredictions: predictions_{name}.jsonl\\n"
        "metrics: [exact_match]\\nseed: 0\\n", encoding="utf-8")
print("accuracy  v1:", sum(v1_ok) / N, " v2_reworded:", sum(v2_noise_ok) / N,
      " v2_shortened:", sum(v2_bad_ok) / N)'''

LMEVAL = '''import hashlib


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def is_prime(k):
    return k > 1 and all(k % d for d in range(2, int(k ** 0.5) + 1))

def lm_eval_samples(correct, seed):
    """Rows shaped like lm-evaluation-harness `--log_samples` output for a yes/no task."""
    r = random.Random(seed)
    rows = []
    for i, ok in enumerate(correct):
        k = 10 + i
        doc = {"question": f"Is {k} a prime number?", "answer": "yes" if is_prime(k) else "no"}
        prompt = f"Q: {doc['question']}\\nA:"
        resp = [[f"{-r.random():.3f}", bool(ok)]]
        rows.append({
            "doc_id": i, "doc": doc, "target": doc["answer"],
            "arguments": [[prompt, " " + doc["answer"]]], "resps": [resp], "filtered_resps": resp,
            "filter": "none", "metrics": ["acc"],
            "doc_hash": sha(json.dumps(doc, indent=2, default=str, ensure_ascii=False)),
            "prompt_hash": sha(prompt), "target_hash": sha(doc["answer"]),
            "acc": float(ok),
        })
    return rows

# 250 documents. Checkpoint 1: 150/250 = 60.0%. Checkpoint 2: 165/250 = 66.0% (8 worse, 23 better).
ck1_ok, ck2_ok = pattern(both=142, only_first=8, only_second=23, neither=77, seed=41)
write_jsonl("samples_yesno_ckpt1.jsonl", lm_eval_samples(ck1_ok, 51))
write_jsonl("samples_yesno_ckpt2.jsonl", lm_eval_samples(ck2_ok, 52))
print("wrote samples_yesno_ckpt1.jsonl and samples_yesno_ckpt2.jsonl (250 samples each)")'''

WORKFLOW = '''workflow = """\\
# .github/workflows/eval.yml
name: eval
on: [pull_request]          # never pull_request_target: the PR's code runs in this job
permissions:
  contents: read
jobs:
  eval:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: python -m pip install --pre osel   # pin the exact version you tested with
      - run: osel eval run evals/config.yaml --output current.json
      - run: >-
          osel check --baseline evals/baseline.json --current current.json
          --require-ci --paired-method auto --max-drop exact_match=0.02
"""
Path(".github/workflows").mkdir(parents=True, exist_ok=True)
Path(".github/workflows/eval.yml").write_text(workflow, encoding="utf-8")
print(workflow)'''


def nb3():
    return [
        ("md", """# Exercise 3: Gate a prompt change in CI

*OSEL workshop, part 3 of 3 (about 20 minutes).* {badge}

Your team classifies support tickets into four categories with an LLM prompt. A baseline run of
**prompt v1** is committed to the repository. Every pull request that changes the prompt should be
checked automatically: block real regressions, but do not block changes that are within noise.

You will:

1. Score the baseline and two candidate prompts on a 400-ticket eval set.
2. See why a plain "accuracy must not drop" rule blocks harmless changes.
3. Use `osel check --require-ci --paired-method auto` so only real regressions fail.
4. Write the GitHub Actions workflow that runs the check on every pull request.
5. Import **lm-evaluation-harness** per-sample logs and gate those the same way.

The prompts are simulated (no API key, no network): their answers are generated below."""),
        ("code", SETUP),
        ("code", HELPERS.format(name="ex3").replace("\n\nfrom osel import stats\n", "\n")),
        ("md", "## 1. The eval set and three prompts"),
        ("code", TICKETS),
        ("code", '''osel_cli("eval run v1.yaml -o baseline.json --quiet")
osel_cli("eval run v2_reworded.yaml -o reworded.json --quiet")
osel_cli("eval run v2_shortened.yaml -o shortened.json --quiet")'''),
        ("md", """## 2. The naive gate: fail on any drop

`osel check` exits **0** when no metric regressed and **1** when one did; CI systems fail the job
on a non-zero exit. With no options, any drop at all is a regression."""),
        ("code", 'osel_cli("check --baseline baseline.json --current reworded.json")'),
        ("md", """The reworded prompt is 1 point lower: 16 tickets got worse and 12 got better. Is that a real
regression? Look at the paired comparison:"""),
        ("code", 'osel_cli("compare baseline.json reworded.json --paired-method auto")'),
        ("md", """## 3. A gate that ignores noise

`--require-ci` adds a condition: a drop only counts when the paired 95% interval **excludes zero**.
`--paired-method auto` makes that interval exact for pass/fail metrics.
`--max-drop exact_match=0.02` additionally allows a drop of up to 2 points."""),
        ("todo",
         '''# TODO (predict first): which of the two candidates will FAIL this gate?
# Write the exit code you expect for each (0 = pass, 1 = regression), then run the next cell.
expect_reworded = None
expect_shortened = None
print(expect_reworded, expect_shortened)''',
         '''expect_reworded = 0    # 1-point drop, interval includes 0 -> not a regression
expect_shortened = 1   # 6-point drop, 32 worse vs 8 better -> interval excludes 0
print(expect_reworded, expect_shortened)'''),
        ("code", '''GATE = "--require-ci --paired-method auto --max-drop exact_match=0.02"
code_reworded = osel_cli(f"check --baseline baseline.json --current reworded.json {GATE}")
print()
code_shortened = osel_cli(f"check --baseline baseline.json --current shortened.json {GATE}")'''),
        ("md", """**Discuss:** with `--require-ci`, a small eval set lets more real regressions through (the interval
is wide). What is the trade-off, and how would you use `osel power` from Exercise 2 to size the
eval set for this gate?"""),
        ("md", """## 4. Put it in CI

The same command runs in any CI system. Here is a GitHub Actions workflow. The `osel check` step
exits 1 on a regression, which fails the pull request's check. (The repository also ships a
composite action, `orridian/osel/integrations/github-action`, with a `require-ci` input; it uses
the default bootstrap interval, so the plain commands below are used here.)"""),
        ("code", WORKFLOW),
        ("todo",
         '''# TODO: the baseline file must be committed. Which command creates evals/baseline.json,
# and when should you re-run it? Write it as a string.
make_baseline = ""
print(make_baseline)''',
         '''make_baseline = "osel eval run evals/config.yaml --output evals/baseline.json"
print(make_baseline)
# Re-run it deliberately, in its own pull request, when you accept a new level of quality or
# when the dataset or a metric version changes (then `osel check` exits 2: incompatible runs).'''),
        ("md", """## 5. Already using lm-evaluation-harness?

`lm_eval ... --log_samples` writes one JSON line per document with its per-sample score. `osel import
lm-eval` turns that file into an osel run (it does not re-score anything), so you can compare
checkpoints question by question and gate them in CI. (promptfoo users: `osel import promptfoo
results.json` does the same for `promptfoo eval -o results.json`.)

The next cell writes two small sample files in lm-eval's format for a yes/no task with 250
documents, as two checkpoints of the same model would produce."""),
        ("code", LMEVAL),
        ("todo",
         '''# TODO: import both files as runs ck1.json and ck2.json (metric: acc), then compare them
# with the exact paired method. Replace the ... below and remove the # signs.
# osel_cli("import lm-eval samples_yesno_ckpt1.jsonl --metric acc -o ...")
# osel_cli("import lm-eval ...")
# osel_cli("compare ... --paired-method auto")''',
         '''osel_cli("import lm-eval samples_yesno_ckpt1.jsonl --metric acc -o ck1.json")
osel_cli("import lm-eval samples_yesno_ckpt2.jsonl --metric acc -o ck2.json")
osel_cli("compare ck1.json ck2.json --paired-method auto")'''),
        ("todo",
         '''# TODO: is checkpoint 2 a real improvement? (True / False) And would the gate from
# section 3 fail if checkpoint 2 were the baseline and checkpoint 1 the candidate?
ckpt2_really_better = None
# Try it: osel_cli(f"check --baseline ck2.json --current ck1.json {GATE.replace('exact_match', 'acc')}")''',
         '''ckpt2_really_better = True   # CKPT_SUMMARY
osel_cli(f"check --baseline ck2.json --current ck1.json {GATE.replace('exact_match', 'acc')}")
# Going back from checkpoint 2 to checkpoint 1 is a 6-point drop whose interval excludes 0,
# so the gate fails (exit 1).'''),
        ("md", """## Takeaways

- A gate on raw accuracy blocks harmless changes; a gate with `--require-ci --paired-method auto`
  blocks only drops that are larger than the noise.
- The baseline run is a committed file; refresh it on purpose, in its own pull request.
- `osel check` uses exit codes (0 pass, 1 regression, 2 invalid input), so it works in any CI.
- If you already run lm-evaluation-harness or promptfoo, import their per-sample output instead
  of re-running anything.

**Optional feedback:** if osel worked for you, the 30-second
["I ran osel" check-in](https://github.com/orridian/osel/issues/new?template=i_ran_osel.yml) (a public GitHub issue form, no personal data asked for) is the
only way the project learns that, because osel has no telemetry. Workshop comments are welcome in
[GitHub Discussions](https://github.com/orridian/osel/discussions). Please do not post personal data or anything confidential."""),
    ]


NOTEBOOKS = {
    "01-is-b-really-better": nb1,
    "02-how-many-questions": nb2,
    "03-gate-a-prompt-change-in-ci": nb3,
}

# Numbers quoted in solution cells, copied from osel's output. If osel's numbers change,
# re-execute the solution notebooks and update these.
FACTS = {
    "NEEDED_R10": "920",
    "NEEDED_R20": "1800",
    "CKPT_SUMMARY": "23 better vs 8 worse; McNemar p = 0.011; interval [+0.016, +0.103]",
}


def build(name, spec, solution):
    fname = f"{name}{'-solution' if solution else ''}.ipynb"
    cells = []
    for item in spec():
        kind = item[0]
        if kind == "md":
            text = item[1].replace("{badge}", colab_badge(fname))
            if solution and text.startswith("# Exercise"):
                first, rest = text.split("\n", 1)
                text = first + " (solutions)\n" + rest
            cells.append(nbf.v4.new_markdown_cell(text))
        elif kind == "code":
            cells.append(nbf.v4.new_code_cell(item[1]))
        elif kind == "todo":
            src = item[2] if solution else item[1]
            for key, value in FACTS.items():
                src = src.replace(key, value)
            cells.append(nbf.v4.new_code_cell(src))
    nb = nbf.v4.new_notebook(cells=cells)
    nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    nb.metadata["language_info"] = {"name": "python"}
    nb.metadata["colab"] = {"provenance": []}
    nbf.write(nb, OUT / fname)
    print("wrote", fname)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, spec in NOTEBOOKS.items():
        build(name, spec, solution=False)
        build(name, spec, solution=True)
