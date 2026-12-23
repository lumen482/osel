"""Compare two judges answer by answer: which one matches the human label more often?

    python compare_judges.py human.jsonl judge_short.jsonl judge_rubric.jsonl
    python compare_judges.py human.jsonl judge_short.jsonl judge_rubric.jsonl --only fail

--only LABEL keeps the answers that people gave that label.
"""

import argparse
import sys

import osel
from osel.agreement import load_labels
from osel.report import render_comparison


def judge_run(human, judge, name):
    """An osel run whose exact_match score is 1 where the judge gave the human label."""
    examples = [{"id": i, "input": i, "reference": label} for i, label in human.items()]
    return osel.evaluate(examples, predictions=judge, metrics=["exact_match"], name=name)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare two judges against the same human labels.")
    parser.add_argument("human")
    parser.add_argument("first")
    parser.add_argument("second")
    parser.add_argument("--only", metavar="LABEL", help="keep only answers people gave this label")
    args = parser.parse_args(argv)

    human, a, b = (load_labels(path).labels for path in (args.human, args.first, args.second))
    for path, labels in ((args.first, a), (args.second, b)):
        if labels.keys() != human.keys():
            different = sorted(labels.keys() ^ human.keys())
            sys.exit(f"{path} and {args.human} label different answers, e.g. {different[:5]}")
        unknown = set(labels.values()) - set(human.values())
        if unknown:  # for example "Fail" instead of "fail", which would count as wrong every time
            sys.exit(f"{path} uses labels that {args.human} never uses: {sorted(unknown, key=repr)}."
                     f" The human labels are {sorted(set(human.values()), key=repr)}.")
    if args.only is not None:
        human = {i: label for i, label in human.items() if label == args.only}
        if not human:
            sys.exit(f"no answer has the human label {args.only!r}")
        a, b = ({i: judge[i] for i in human} for judge in (a, b))

    run_a, run_b = judge_run(human, a, args.first), judge_run(human, b, args.second)
    print(f"baseline = {args.first}, current = {args.second}")
    print("score = share of answers where the judge gave the human label")
    print(render_comparison(osel.compare_runs(run_a, run_b, paired_method="auto")))


if __name__ == "__main__":
    main()
