"""Log demand model training runs to MLflow *during* training.

This complements ``experiments/mlflow_import.py`` (which imports finished
evaluation reports after the fact). Here we log params, metrics, and
artifacts from inside each training entry point, so every run is tracked
as it happens and the experiment reflects real training lineage.

Design goals:

* **Best effort.** A missing ``mlflow`` install or any tracking error
  never fails training -- it prints a note and returns ``None``.
* **Low touch.** Each training ``main()`` adds a few lines calling
  :func:`log_training_run` with the report it already builds.
* **Automatic metrics.** Numeric leaves of the report whose key names an
  error metric (mae, rmse, ...) are logged as metrics; the rest become
  params. Explicit ``metrics`` / ``params`` override the auto-extracted
  values.
"""

from __future__ import annotations

import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parents[3]

# Keep training lineage in its own experiment, separate from the imported
# post-hoc evaluations in mlflow_import.py.
DEFAULT_EXPERIMENT = "DATA 226 demand training"
DEFAULT_TRACKING_URI = os.environ.get("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")

# A numeric leaf whose flattened key matches this is logged as a metric.
_METRIC_RE = re.compile(r"(mae|rmse|r2|error|loss|accuracy)", re.IGNORECASE)
# MLflow keys allow [alnum _ - . / space]; replace anything else.
_KEY_RE = re.compile(r"[^0-9A-Za-z_.\-/ ]")
_MAX_PARAMS = 100
_PARAM_LEN = 250


def _sanitize(key: str) -> str:
    """Make an arbitrary dotted path safe for an MLflow metric/param key."""
    return _KEY_RE.sub("_", key)[:250]


def _flatten(obj: Any, prefix: str = "") -> Iterable[tuple[str, Any]]:
    """Yield (dotted_key, scalar) for every leaf of a nested dict/list."""
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            child = f"{prefix}.{key}" if prefix else str(key)
            yield from _flatten(value, child)
    elif isinstance(obj, (list, tuple)):
        for index, value in enumerate(obj):
            yield from _flatten(value, f"{prefix}.{index}")
    else:
        yield prefix, obj


def summarize_report(report: Mapping[str, Any]) -> tuple[dict[str, str], dict[str, float]]:
    """Split a report dict into (params, metrics).

    Pure and mlflow-free so it is easy to unit test. Numeric leaves whose
    key names an error metric become metrics; other scalars become params
    (capped and truncated to respect MLflow limits).
    """
    params: dict[str, str] = {}
    metrics: dict[str, float] = {}
    for raw_key, value in _flatten(dict(report)):
        if not raw_key:
            continue
        key = _sanitize(raw_key)
        if isinstance(value, bool):
            if len(params) < _MAX_PARAMS:
                params[key] = str(value)
        elif isinstance(value, (int, float)):
            number = float(value)
            if _METRIC_RE.search(raw_key) and math.isfinite(number):
                metrics[key] = number
            elif len(params) < _MAX_PARAMS:
                params[key] = str(value)[:_PARAM_LEN]
        elif isinstance(value, str) and len(params) < _MAX_PARAMS:
            params[key] = value[:_PARAM_LEN]
    return params, metrics


def _git_commit() -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return completed.stdout.strip() or None
    except Exception:
        return None


def log_training_run(
    report: Mapping[str, Any],
    *,
    run_name: str,
    model_name: str,
    model_dir: str | os.PathLike[str] | None = None,
    params: Mapping[str, Any] | None = None,
    metrics: Mapping[str, float] | None = None,
    tags: Mapping[str, str] | None = None,
    tracking_uri: str = DEFAULT_TRACKING_URI,
    experiment: str = DEFAULT_EXPERIMENT,
) -> str | None:
    """Log one training run to MLflow. Returns the run_id, or ``None``.

    Never raises: if ``mlflow`` is unavailable or tracking fails, it prints
    a short note and returns ``None`` so training is unaffected. The whole
    ``report`` is logged as ``report.json``; ``model_dir`` (if it exists) is
    logged under ``model/``.
    """
    try:
        import mlflow
    except Exception as exc:  # mlflow not installed in this environment
        print(f"[mlflow_logging] mlflow unavailable ({exc}); run not logged", flush=True)
        return None

    try:
        mlflow.set_tracking_uri(tracking_uri)
        mlflow.set_experiment(experiment)

        auto_params, auto_metrics = summarize_report(report)
        if params:
            auto_params.update(
                {_sanitize(str(k)): str(v)[:_PARAM_LEN] for k, v in params.items()}
            )
        if metrics:
            auto_metrics.update(
                {
                    _sanitize(str(k)): float(v)
                    for k, v in metrics.items()
                    if isinstance(v, (int, float)) and math.isfinite(float(v))
                }
            )

        with mlflow.start_run(run_name=run_name) as run:
            mlflow.set_tag("model_name", model_name)
            commit = _git_commit()
            if commit:
                mlflow.set_tag("git_commit", commit)
            if tags:
                for key, value in tags.items():
                    mlflow.set_tag(_sanitize(str(key)), str(value)[:_PARAM_LEN])
            for key, value in auto_params.items():
                mlflow.log_param(key, value)
            for key, value in auto_metrics.items():
                mlflow.log_metric(key, value)

            with tempfile.TemporaryDirectory() as tmp:
                report_path = Path(tmp) / "report.json"
                report_path.write_text(
                    json.dumps(report, indent=2, default=str), encoding="utf-8"
                )
                mlflow.log_artifact(str(report_path))

            if model_dir is not None and Path(model_dir).exists():
                mlflow.log_artifacts(str(model_dir), artifact_path="model")

            return run.info.run_id
    except Exception as exc:
        print(f"[mlflow_logging] logging failed ({exc}); training unaffected", flush=True)
        return None