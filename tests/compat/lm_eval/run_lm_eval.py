"""Run lm-evaluation-harness offline on a 10-document local task with a scripted model.

Usage (inside an environment where only lm-eval is installed)::

    python run_lm_eval.py baseline|current OUTPUT_DIR

The scripted model answers each question with the ``baseline`` or ``current`` field of its document
in ``data.jsonl``, so the two runs differ in a known way. Everything else is lm-eval's own code path:
its CLI, task loading (the ``json`` dataset builder on a local file), exact_match scoring and the
``--log_samples`` writer. No model download, no API key, no network.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from lm_eval.api.model import LM
from lm_eval.api.registry import register_model

HERE = Path(__file__).resolve().parent
DATA = HERE / "data.jsonl"
PROMPT = "What is the capital of {country}?"

TASK_YAML = """\
task: osel_compat
dataset_path: json
dataset_kwargs:
  data_files:
    test: {data}
test_split: test
output_type: generate_until
doc_to_text: "What is the capital of {{{{country}}}}?"
doc_to_target: "{{{{answer}}}}"
generation_kwargs:
  until: ["\\n"]
  do_sample: false
metric_list:
  - metric: exact_match
    aggregation: mean
    higher_is_better: true
metadata:
  version: 1.0
"""


def _answers(variant: str) -> dict[str, str]:
    docs = [json.loads(line) for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip()]
    return {PROMPT.format(country=d["country"]): d[variant] for d in docs}


@register_model("osel_scripted")
class ScriptedLM(LM):
    answers: dict[str, str] = {}

    def __init__(self, *args: object, **kwargs: object) -> None:  # ignores batch_size, device, ...
        super().__init__()

    @classmethod
    def create_from_arg_string(cls, arg_string: str, additional_config: dict | None = None) -> ScriptedLM:
        return cls()

    def generate_until(self, requests, disable_tqdm: bool = False):  # type: ignore[no-untyped-def]
        return [self.answers[r.arguments[0].strip()] for r in requests]

    def loglikelihood(self, requests, disable_tqdm: bool = False):  # type: ignore[no-untyped-def]
        raise NotImplementedError

    def loglikelihood_rolling(self, requests, disable_tqdm: bool = False):  # type: ignore[no-untyped-def]
        raise NotImplementedError


def main() -> None:
    variant, out = sys.argv[1], sys.argv[2]
    if variant not in ("baseline", "current"):
        raise SystemExit("variant must be baseline or current")
    ScriptedLM.answers = _answers(variant)
    with tempfile.TemporaryDirectory() as tasks:
        Path(tasks, "osel_compat.yaml").write_text(
            TASK_YAML.format(data=json.dumps(DATA.as_posix())), encoding="utf-8"
        )
        # The legacy argument form (no `run` subcommand) works on old and new lm-eval releases.
        sys.argv = [
            "lm_eval", "--model", "osel_scripted", "--tasks", "osel_compat", "--include_path", tasks,
            "--output_path", out, "--log_samples", "--batch_size", "1",
        ]
        from lm_eval.__main__ import cli_evaluate

        cli_evaluate()


if __name__ == "__main__":
    main()
