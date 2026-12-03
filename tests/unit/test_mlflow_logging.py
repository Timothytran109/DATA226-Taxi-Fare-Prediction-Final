"""Unit tests for training-time MLflow logging helpers.

These cover the pure report-summarization logic (no mlflow or Spark needed)
and that log_training_run degrades gracefully when mlflow is unavailable.
"""

from __future__ import annotations

import builtins

from taxi_intelligence.experiments import mlflow_logging


def test_summarize_splits_metrics_and_params():
    report = {
        "identity": {"model": "weekly"},
        "validation": {"mae": 2.9797, "rmse": 4.1},
        "row_counts": {"train": 100, "test": 50},
        "flag": True,
        "nested": {"held_out_mae": 3.4851},
    }
    params, metrics = mlflow_logging.summarize_report(report)

    assert metrics["validation.mae"] == 2.9797
    assert metrics["validation.rmse"] == 4.1
    assert metrics["nested.held_out_mae"] == 3.4851
    assert params["identity.model"] == "weekly"
    assert params["row_counts.train"] == "100"
    assert params["flag"] == "True"
    # A count is not an error metric, so it must not be logged as one.
    assert "row_counts.train" not in metrics


def test_summarize_skips_non_finite_metrics():
    report = {"validation": {"mae": float("nan"), "rmse": float("inf")}}
    _, metrics = mlflow_logging.summarize_report(report)
    assert metrics == {}


def test_sanitize_replaces_illegal_characters():
    assert mlflow_logging._sanitize("a@b#c") == "a_b_c"
    # Allowed characters are preserved.
    assert mlflow_logging._sanitize("split.train/mae-1") == "split.train/mae-1"


def test_log_training_run_returns_none_without_mlflow(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "mlflow" or name.startswith("mlflow."):
            raise ImportError("mlflow not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    result = mlflow_logging.log_training_run(
        {"validation": {"mae": 1.0}},
        run_name="unit_test_run",
        model_name="demand-weekly-baseline",
    )
    assert result is None