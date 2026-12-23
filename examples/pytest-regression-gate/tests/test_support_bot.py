"""The team's tests: one per case. Each records a score for the gate in test_no_real_regression.py."""

import re

import pytest
import support_bot
from regression_gate import load_cases


@pytest.mark.parametrize("case", load_cases(), ids=lambda case: case["id"])
def test_answer(case, app_version, scores):
    reply = support_bot.answer(case, app_version)
    # Things that must always hold stay ordinary asserts.
    assert reply.strip()
    # Quality is recorded, not asserted: one wrong answer should not turn the build red.
    right = re.search(rf"\b{re.escape(case['expected'])}\b", reply) is not None
    scores[case["id"]] = 1 if right else 0
