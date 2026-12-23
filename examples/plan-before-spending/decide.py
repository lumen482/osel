"""Apply the rule in plan.json to the full run.

    python decide.py runs/full_v1.json runs/full_v2.json

Exit code 0: the rule was applied. Exit code 2: there is no plan, or the run does not match it.
"""

import argparse
import json
import sys

import osel


def main(argv=None):
    parser = argparse.ArgumentParser(description="Apply the rule in plan.json to the full run.")
    parser.add_argument("old_run")
    parser.add_argument("new_run")
    args = parser.parse_args(argv)
    try:
        with open("plan.json", encoding="utf-8") as f:
            plan = json.load(f)
    except FileNotFoundError:
        print("STOP: there is no plan.json here. Write it with plan.py before you look at the full run.")
        return 2
    old, new = osel.load_run(args.old_run), osel.load_run(args.new_run)
    comparison = osel.compare_runs(old, new, paired_method="auto")
    result = next(m for m in comparison.metrics if m.metric == plan["metric"])

    print(f"Old: {old.name} ({result.baseline_mean:.1%} right)."
          f" New: {new.name} ({result.current_mean:.1%} right).")
    print(f"Planned: {plan['questions']} questions. Answered by both prompts: {result.paired_n}.")
    if result.paired_n != plan["questions"]:
        print("STOP: the run does not match the plan. Finish the run, or write a new plan and start again.")
        return 2

    low, high = 100 * result.paired_ci_low, 100 * result.paired_ci_high
    print(f"Rule: {plan['rule']}.")
    print(f"Measured: {100 * result.paired_mean_diff:+.1f} points, 95% interval {low:+.1f} to {high:+.1f}.")
    if low > 0:
        print("DECISION: switch to v2.")
        if low < 100 * plan["smallest_gap_worth_finding"]:
            print(f"Note: the gain may be smaller than {100 * plan['smallest_gap_worth_finding']:g} points;"
                  " the interval includes such values.")
    else:
        print("DECISION: keep v1. This does not show that the prompts are equally good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
