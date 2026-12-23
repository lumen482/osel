"""OSEL: local-first, reproducible evaluation runs."""

from __future__ import annotations

__version__ = "0.1.0a7"

from osel.compare import Comparison, compare_runs, find_regressions
from osel.config import EvalConfig, config_from_mapping, load_config
from osel.dataset import Dataset, dataset_from_records, load_dataset
from osel.errors import IncompatibleRunsError, InvalidInputError, OselError
from osel.importers import (
    import_deepeval,
    import_lighteval,
    import_lm_eval,
    import_promptfoo,
    import_scores,
)
from osel.metrics import Metric
from osel.record import RunRecord, load_run, save_run
from osel.repeated import RepeatedComparison, compare_repeated
from osel.runner import evaluate, run_evaluation
from osel.schema import Example

__all__ = [
    "Comparison",
    "Dataset",
    "EvalConfig",
    "Example",
    "IncompatibleRunsError",
    "InvalidInputError",
    "Metric",
    "OselError",
    "RunRecord",
    "__version__",
    "compare_runs",
    "compare_repeated",
    "RepeatedComparison",
    "config_from_mapping",
    "dataset_from_records",
    "evaluate",
    "find_regressions",
    "import_deepeval",
    "import_lighteval",
    "import_lm_eval",
    "import_promptfoo",
    "import_scores",
    "load_config",
    "load_dataset",
    "load_run",
    "run_evaluation",
    "save_run",
]
