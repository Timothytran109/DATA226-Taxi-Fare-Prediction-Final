"""Log the full-span training report and models to MLflow.

``models/fullspan_train.py`` writes ``artifacts/fullspan-2023/report.json`` plus
the trained Spark models. This logs one MLflow run per task (fare, demand) with
the dataset facts as params, every MAE/RMSE as metrics, and the report and
model folders as artifacts. It needs only MLflow, not Spark, so run it from
the MLflow environment (``requirements/mlflow.lock``)::

    PYTHONPATH=src .venv-mlflow/bin/python -m taxi_intelligence.experiments.fullspan_mlflow
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from taxi_intelligence.experiments import mlflow_logging

DEFAULT_ARTIFACTS = Path("artifacts/fullspan-2023")
EXPERIMENT = "DATA 226 full-span training (2023 -> 2024)"


def run(artifacts: Path) -> dict:
    report = json.loads((artifacts / "report.json").read_text(encoding="utf-8"))
    dataset = {k: v for k, v in report["dataset"].items() if k != "files"}
    shared = {
        "months": f"{dataset['months'][0]} to {dataset['months'][-1]}",
        "month_count": dataset["month_count"],
        "raw_rows": dataset["raw_rows"],
        "accepted_rows": dataset["accepted_rows"],
        "uncompressed_gb": round((dataset.get("uncompressed_bytes") or 0) / 1e9, 2),
        "split_train": report["split"]["train"],
        "split_validation": report["split"]["validation"],
        "split_test": report["split"]["test"],
    }
    runs = {}
    for task, model_name in (("fare", "fare-fullspan"), ("demand", "demand-fullspan")):
        runs[task] = mlflow_logging.log_training_run(
            {"dataset": dataset, "split": report["split"], task: report[task]},
            run_name=f"{task}_fullspan_train2023_test2024",
            model_name=model_name,
            model_dir=artifacts / task,
            params=shared,
            experiment=EXPERIMENT,
        )
    return runs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS)
    args = parser.parse_args()
    print(json.dumps(run(args.artifacts), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
