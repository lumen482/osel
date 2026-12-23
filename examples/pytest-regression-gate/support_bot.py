"""Stand-in for your LLM app. It replays SYNTHETIC recorded answers, so it needs no API key.

Replace `answer` with a call to your real app.
"""

import json
from functools import cache
from pathlib import Path

HERE = Path(__file__).parent


@cache
def _recorded(version):
    with open(HERE / "answers" / f"{version}.jsonl", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    return {row["id"]: row["answer"] for row in rows}


def answer(case, version):
    return _recorded(version)[case["id"]]
