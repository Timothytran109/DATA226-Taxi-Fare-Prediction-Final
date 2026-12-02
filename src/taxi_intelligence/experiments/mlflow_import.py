"""Import completed January evaluation reports into a local MLflow experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
EXPERIMENT_NAME = "DATA 226 January 2024 evaluations"
DEFAULT_TRACKING_URI = "sqlite:///mlflow.db"
REPORT_PATHS = {
    "weekly_demand": Path(
        "data/demand/baseline/yellow/year=2024/month=01/v1/"
        "batch=1bcc19788217afd23a681fad/report.json"
    ),
    "demand_linear_regression": Path(
        "artifacts/demand-model/yellow/year=2024/month=01/v1/"
        "batch=faf2bdb5258f3dfa4a37418d/report.json"
    ),
    "demand_delay_scores": Path(
        "data/demand/model-scores/yellow/year=2024/month=01/v1/"
        "batch=12e73454fb110b990a465052/report.json"
    ),
    "route_median_fare": Path(
        "data/demand/yellow/year=2024/month=01/v1/fare-baseline/report.json"
    ),
    "fare_linear_regression": Path("artifacts/fare-model/january-2024/report.json"),
}
EXPECTED_TOP_LEVEL = {
    "weekly_demand": {
        "eligible_rows",
        "identity",
        "inventory",
        "output_relative_path",
        "report_version",
        "schema",
        "splits",
        "target_rows",
    },
    "demand_linear_regression": {
        "coefficients",
        "created_utc",
        "identity",
        "intercept",
        "inventory",
        "model_relative_path",
        "report_version",
        "row_counts",
        "tracking",
        "validation",
    },
    "demand_delay_scores": {
        "affected",
        "affected_keys",
        "affected_keys_by_flag",
        "created_utc",
        "diagnostic_own_flag",
        "excluded_by_reason",
        "excluded_keys",
        "feature_parity",
        "identity",
        "inventory",
        "label",
        "model_frozen_utc",
        "output_relative_paths",
        "overall",
        "paired_keys",
        "replay_example",
        "report_version",
        "schemas",
        "scored_keys",
        "scoring_rows",
    },
    "route_median_fare": {
        "eligibility",
        "evaluation",
        "input",
        "medians",
        "output_report",
        "requested_time_proxy",
        "split_rows",
    },
    "fare_linear_regression": {
        "artifacts",
        "baseline_crosscheck",
        "eligibility",
        "environment",
        "features",
        "input",
        "median_baseline",
        "preprocessing",
        "regression",
        "requested_time_proxy",
        "split_rows",
        "target",
        "test",
        "validation",
    },
}
MISSING_REPORT_CONTEXT = {
    "demand_delay_scores": ("identity.test_window",),
    "route_median_fare": (
        "split_dates.train",
        "split_dates.validation",
        "split_dates.test",
    ),
    "fare_linear_regression": (
        "split_dates.train",
        "split_dates.validation",
        "split_dates.test",
    ),
}
REQUIRED_FIELDS = {
    "weekly_demand": {
        "identity.method",
        "identity.eligibility",
        "identity.availability_assumption",
        "identity.spark_version",
        "identity.input_hourly",
        "output_relative_path",
        *{
            f"splits.{split}.{field}"
            for split in ("train", "validation", "test")
            for field in (
                "start_inclusive",
                "end_exclusive",
                "mae_pickups_per_zone_hour",
                "scored_rows",
                "target_rows",
                "excluded_rows",
            )
        },
    },
    "demand_linear_regression": {
        "identity.features",
        "identity.input_columns",
        "identity.input_hourly",
        "identity.params",
        "identity.train_window",
        "identity.validation_window",
        "identity.weekly_baseline",
        "model_relative_path",
        "row_counts.warmup_rows_not_used",
        "validation.rows",
        "validation.excluded_rows",
        "validation.mae_pickups_per_zone_hour.model",
        "validation.mae_pickups_per_zone_hour.weekly_baseline",
    },
    "demand_delay_scores": {
        "identity.delay_batch",
        "identity.model_report",
        "paired_keys",
        "scored_keys",
        "excluded_keys",
        "affected_keys",
        "affected_keys_by_flag.spread",
        "affected_keys_by_flag.concentrated",
        "affected_keys_by_flag.both",
        "overall.rows",
        "overall.mae_pickups_per_zone_hour",
        "overall.mae_differences",
        "affected.rows",
        "affected.mae_pickups_per_zone_hour",
        "affected.mae_differences",
        "diagnostic_own_flag.spread",
        "diagnostic_own_flag.concentrated",
        "feature_parity.mismatched_rows",
        "feature_parity.predictions_identical",
        "scoring_rows.complete",
        "scoring_rows.spread",
        "scoring_rows.concentrated",
    },
    "route_median_fare": {
        "eligibility.eligible_rows",
        "eligibility.excluded_rows",
        "eligibility.dropoff_not_geographic_rows",
        "eligibility.fare_not_finite_positive_rows",
        "eligibility.both_rules_rows",
        "input.accepted_parquet",
        "input.zone_lookup_sha256",
        "requested_time_proxy",
        "medians.method",
        "medians.accuracy",
        "medians.route_count",
        "medians.overall_training_median_usd",
        "evaluation.validation.mae_usd",
        "evaluation.validation.scored_rows",
        "evaluation.validation.fallback_rows",
        "evaluation.validation.fallback_rate",
        "evaluation.test.mae_usd",
        "evaluation.test.scored_rows",
        "evaluation.test.fallback_rows",
        "evaluation.test.fallback_rate",
        "split_rows.train",
        "split_rows.validation",
        "split_rows.test",
    },
    "fare_linear_regression": {
        "eligibility.eligible_rows",
        "input.accepted_parquet",
        "input.zone_lookup_sha256",
        "target",
        "features.categorical",
        "features.calendar",
        "features.excluded",
        "preprocessing",
        "regression.estimator",
        "regression.parameters",
        "requested_time_proxy",
        "validation.baseline_mae_usd",
        "validation.model_mae_usd",
        "validation.baseline_fallback_rows",
        "validation.model_scored_rows",
        "validation.same_trip_occurrences_verified",
        "test.baseline_mae_usd",
        "test.model_mae_usd",
        "test.model_minus_baseline_mae_usd",
        "test.baseline_fallback_rows",
        "test.model_scored_rows",
        "test.same_trip_occurrences_verified",
        "validation.recommendation",
        "split_rows.train",
        "split_rows.validation",
        "split_rows.test",
    },
}
_DEMAND_SCORE_SECTIONS = (
    "overall",
    "affected",
    "diagnostic_own_flag.spread",
    "diagnostic_own_flag.concentrated",
)
_DEMAND_POLICIES = (
    "complete",
    "concentrated",
    "concentrated_with_fallback",
    "spread",
    "spread_with_fallback",
    "weekly_baseline",
)
_DEMAND_COMPARISONS = {
    "fallback_minus_no_fallback": ("concentrated", "spread"),
    "minus_weekly_baseline": (
        "complete",
        "concentrated",
        "concentrated_with_fallback",
        "spread",
        "spread_with_fallback",
    ),
    "treatment_minus_complete": ("concentrated", "spread"),
}
for _section in _DEMAND_SCORE_SECTIONS:
    REQUIRED_FIELDS["demand_delay_scores"].update(
        {
            f"{_section}.rows",
            *{
                f"{_section}.mae_pickups_per_zone_hour.{policy}"
                for policy in _DEMAND_POLICIES
            },
            *{
                f"{_section}.mae_differences.{comparison_group}.{comparison}"
                for comparison_group, comparisons in _DEMAND_COMPARISONS.items()
                for comparison in comparisons
            },
        }
    )


class ReportSchemaError(ValueError):
    """Raised when an evaluation report differs from the expected schema."""


@dataclass(frozen=True)
class SourceReport:
    alias: str
    path: Path
    relative_path: str
    content: bytes
    data: dict[str, Any]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()


@dataclass(frozen=True)
class RunSpec:
    name: str
    reports: tuple[SourceReport, ...]
    metrics: dict[str, float]
    params: dict[str, str]
    tags: dict[str, str]

    @property
    def fingerprint(self) -> str:
        inputs = [
            {
                "alias": report.alias,
                "path": report.relative_path,
                "sha256": report.sha256,
            }
            for report in self.reports
        ]
        identity = json.dumps(
            {"run_name": self.name, "reports": inputs},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _read_path(data: dict[str, Any], dotted_path: str) -> Any:
    value: Any = data
    for component in dotted_path.split("."):
        if not isinstance(value, dict) or component not in value:
            raise KeyError(dotted_path)
        value = value[component]
    return value


def _report_audit(
    data: dict[str, Any],
    expected_top_level: set[str],
    required_fields: set[str],
) -> tuple[list[str], list[str], list[str]]:
    actual = set(data)
    missing_top_level = sorted(expected_top_level - actual)
    unexpected_top_level = sorted(actual - expected_top_level)
    missing_required = sorted(
        field for field in required_fields if _path_missing(data, field)
    )
    return missing_top_level, unexpected_top_level, missing_required


def _path_missing(data: dict[str, Any], dotted_path: str) -> bool:
    try:
        _read_path(data, dotted_path)
    except KeyError:
        return True
    return False


def _load_reports(root: Path) -> dict[str, SourceReport]:
    reports: dict[str, SourceReport] = {}
    errors: list[str] = []
    for alias, relative_path in REPORT_PATHS.items():
        path = root / relative_path
        if not path.is_file():
            errors.append(f"{alias}: missing source report: {relative_path.as_posix()}")
            continue
        content = path.read_bytes()
        try:
            data = json.loads(content)
        except json.JSONDecodeError as error:
            errors.append(
                f"{alias}: invalid JSON in {relative_path.as_posix()}: {error}"
            )
            continue
        if not isinstance(data, dict):
            errors.append(f"{alias}: report root must be a JSON object")
            continue

        missing, unexpected, missing_required = _report_audit(
            data, EXPECTED_TOP_LEVEL[alias], REQUIRED_FIELDS[alias]
        )
        known_missing = MISSING_REPORT_CONTEXT.get(alias, ())
        print(
            f"REPORT AUDIT {alias}: missing required top-level={missing or 'none'}; "
            f"missing required paths={missing_required or 'none'}; "
            f"unexpected top-level={unexpected or 'none'}; "
            f"missing date context={list(known_missing) or 'none'}"
        )
        if missing:
            errors.append(f"{alias}: missing top-level fields: {', '.join(missing)}")
        if unexpected:
            errors.append(
                f"{alias}: unexpected top-level fields: {', '.join(unexpected)}"
            )
        if missing_required:
            errors.append(
                f"{alias}: missing required paths: {', '.join(missing_required)}"
            )
        reports[alias] = SourceReport(
            alias=alias,
            path=path,
            relative_path=relative_path.as_posix(),
            content=content,
            data=data,
        )
    if errors:
        raise ReportSchemaError("; ".join(errors))
    return reports


def _number(value: Any, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ReportSchemaError(f"{path} must be numeric, got {value!r}")
    result = float(value)
    if not math.isfinite(result):
        raise ReportSchemaError(f"{path} must be finite, got {value!r}")
    return result


def _param(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, separators=(",", ":"))
    return str(value)


def _batch_id(value: str) -> str:
    match = re.search(r"(?:^|/)batch=([^/]+)", value)
    if not match:
        raise ReportSchemaError(f"source path has no batch ID: {value}")
    return match.group(1)


def _add_split_params(
    params: dict[str, str],
    split: str,
    start_inclusive: str,
    end_exclusive: str,
    source: str,
) -> None:
    params[f"split.{split}.start_inclusive"] = start_inclusive
    params[f"split.{split}.end_exclusive"] = end_exclusive
    params[f"split.{split}.date_source"] = source


def _weekly_demand(reports: dict[str, SourceReport]) -> RunSpec:
    report = reports["weekly_demand"].data
    identity = report["identity"]
    metrics: dict[str, float] = {}
    params: dict[str, str] = {
        "method": identity["method"],
        "eligibility": identity["eligibility"],
        "availability_assumption": identity["availability_assumption"],
        "spark_version": identity["spark_version"],
        "source.hourly_batch_id": _batch_id(identity["input_hourly"]),
        "source.weekly_baseline_batch_id": _batch_id(report["output_relative_path"]),
    }
    for split_name, split in report["splits"].items():
        metrics[f"{split_name}_mae_pickups_per_zone_hour"] = _number(
            split["mae_pickups_per_zone_hour"], f"splits.{split_name}.mae"
        )
        metrics[f"{split_name}_scored_rows_count"] = _number(
            split["scored_rows"], f"splits.{split_name}.scored_rows"
        )
        metrics[f"{split_name}_target_rows_count"] = _number(
            split["target_rows"], f"splits.{split_name}.target_rows"
        )
        metrics[f"{split_name}_excluded_rows_count"] = _number(
            split["excluded_rows"], f"splits.{split_name}.excluded_rows"
        )
        _add_split_params(
            params,
            split_name,
            split["start_inclusive"],
            split["end_exclusive"],
            "weekly baseline source report",
        )
    return RunSpec(
        name="weekly_demand",
        reports=(reports["weekly_demand"],),
        metrics=metrics,
        params=params,
        tags={"evaluation.type": "weekly_demand_baseline"},
    )


def _add_demand_score_section(
    metrics: dict[str, float], prefix: str, section: dict[str, Any]
) -> None:
    metrics[f"{prefix}_scored_rows_count"] = _number(section["rows"], f"{prefix}.rows")
    for policy, value in section["mae_pickups_per_zone_hour"].items():
        metrics[f"{prefix}_{policy}_mae_pickups_per_zone_hour"] = _number(
            value, f"{prefix}.mae_pickups_per_zone_hour.{policy}"
        )
    for comparison_group, comparisons in section["mae_differences"].items():
        for comparison, value in comparisons.items():
            metrics[
                f"{prefix}_{comparison_group}_{comparison}_mae_delta_pickups_per_zone_hour"
            ] = _number(
                value,
                f"{prefix}.mae_differences.{comparison_group}.{comparison}",
            )


def _demand_model(reports: dict[str, SourceReport]) -> RunSpec:
    model_report = reports["demand_linear_regression"].data
    score_report = reports["demand_delay_scores"].data
    model_identity = model_report["identity"]
    score_identity = score_report["identity"]
    metrics: dict[str, float] = {
        "validation_model_mae_pickups_per_zone_hour": _number(
            model_report["validation"]["mae_pickups_per_zone_hour"]["model"],
            "validation.model_mae",
        ),
        "validation_weekly_baseline_mae_pickups_per_zone_hour": _number(
            model_report["validation"]["mae_pickups_per_zone_hour"]["weekly_baseline"],
            "validation.weekly_baseline_mae",
        ),
        "validation_scored_rows_count": _number(
            model_report["validation"]["rows"], "validation.rows"
        ),
        "validation_excluded_rows_count": _number(
            model_report["validation"]["excluded_rows"], "validation.excluded_rows"
        ),
        "test_paired_keys_count": _number(score_report["paired_keys"], "paired_keys"),
        "test_scored_keys_count": _number(score_report["scored_keys"], "scored_keys"),
        "test_excluded_keys_count": _number(
            score_report["excluded_keys"], "excluded_keys"
        ),
        "test_affected_keys_count": _number(
            score_report["affected_keys"], "affected_keys"
        ),
        "test_feature_parity_mismatched_rows_count": _number(
            score_report["feature_parity"]["mismatched_rows"],
            "feature_parity.mismatched_rows",
        ),
    }
    for flag, count in score_report["affected_keys_by_flag"].items():
        metrics[f"test_{flag}_flagged_keys_count"] = _number(
            count, f"affected_keys_by_flag.{flag}"
        )
    for scenario, count in score_report["scoring_rows"].items():
        metrics[f"test_{scenario}_scoring_rows_count"] = _number(
            count, f"scoring_rows.{scenario}"
        )
    _add_demand_score_section(metrics, "test_overall", score_report["overall"])
    _add_demand_score_section(metrics, "test_affected", score_report["affected"])
    for flag, section in score_report["diagnostic_own_flag"].items():
        _add_demand_score_section(metrics, f"test_own_{flag}_flag", section)

    train_start, train_end = model_identity["train_window"]
    validation_start, validation_end = model_identity["validation_window"]
    params: dict[str, str] = {
        "model": model_identity["params"]["regressor"],
        "model.parameters": _param(model_identity["params"]),
        "input_columns": _param(model_identity["input_columns"]),
        "warmup_rows_not_used": str(model_report["row_counts"]["warmup_rows_not_used"]),
        "source.hourly_batch_id": _batch_id(model_identity["input_hourly"]),
        "source.weekly_baseline_batch_id": _batch_id(model_identity["weekly_baseline"]),
        "source.demand_model_batch_id": _batch_id(model_report["model_relative_path"]),
        "source.delay_simulation_batch_id": _batch_id(score_identity["delay_batch"]),
        "test_split_dates_source": "docs/handoffs/demand-model.md",
        "feature_parity_predictions_identical": str(
            score_report["feature_parity"]["predictions_identical"]
        ).lower(),
    }
    for feature in model_identity["features"]:
        params[f"feature.{feature['name']}"] = (
            f"{feature['from']} (encoding: {feature['encoding']})"
        )
    _add_split_params(params, "train", train_start, train_end, "model report")
    _add_split_params(
        params, "validation", validation_start, validation_end, "model report"
    )
    _add_split_params(
        params,
        "test",
        "2024-01-25T00:00:00",
        "2024-02-01T00:00:00",
        "docs/handoffs/demand-model.md; absent from score report",
    )
    return RunSpec(
        name="demand_linear_regression",
        reports=(
            reports["weekly_demand"],
            reports["demand_linear_regression"],
            reports["demand_delay_scores"],
        ),
        metrics=metrics,
        params=params,
        tags={"evaluation.type": "demand_linear_regression_with_delay_scenarios"},
    )


def _fare_split_params(params: dict[str, str], source: str) -> None:
    _add_split_params(
        params, "train", "2024-01-01T00:00:00", "2024-01-22T00:00:00", source
    )
    _add_split_params(
        params, "validation", "2024-01-22T00:00:00", "2024-01-25T00:00:00", source
    )
    _add_split_params(
        params, "test", "2024-01-25T00:00:00", "2024-02-01T00:00:00", source
    )


def _fare_baseline(reports: dict[str, SourceReport]) -> RunSpec:
    report = reports["route_median_fare"].data
    metrics: dict[str, float] = {
        "eligible_rows_count": _number(
            report["eligibility"]["eligible_rows"], "eligibility.eligible_rows"
        ),
        "excluded_rows_count": _number(
            report["eligibility"]["excluded_rows"], "eligibility.excluded_rows"
        ),
        "dropoff_not_geographic_rows_count": _number(
            report["eligibility"]["dropoff_not_geographic_rows"],
            "eligibility.dropoff_not_geographic_rows",
        ),
        "fare_not_finite_positive_rows_count": _number(
            report["eligibility"]["fare_not_finite_positive_rows"],
            "eligibility.fare_not_finite_positive_rows",
        ),
        "both_eligibility_rules_rows_count": _number(
            report["eligibility"]["both_rules_rows"],
            "eligibility.both_rules_rows",
        ),
        "training_overall_median_usd": _number(
            report["medians"]["overall_training_median_usd"],
            "medians.overall_training_median_usd",
        ),
    }
    params: dict[str, str] = {
        "estimator": "route median by pickup/drop-off zone pair",
        "median_method": report["medians"]["method"],
        "median_accuracy": str(report["medians"]["accuracy"]),
        "training_route_count": str(report["medians"]["route_count"]),
        "requested_time_proxy": report["requested_time_proxy"],
        "source.accepted_trip_batch_id": _batch_id(report["input"]["accepted_parquet"]),
        "source.zone_lookup_sha256": report["input"]["zone_lookup_sha256"],
    }
    for split in ("train", "validation", "test"):
        metrics[f"{split}_rows_count"] = _number(
            report["split_rows"][split], f"split_rows.{split}"
        )
    for split in ("validation", "test"):
        evaluation = report["evaluation"][split]
        metrics[f"{split}_mae_usd"] = _number(
            evaluation["mae_usd"], f"evaluation.{split}.mae_usd"
        )
        metrics[f"{split}_scored_rows_count"] = _number(
            evaluation["scored_rows"], f"evaluation.{split}.scored_rows"
        )
        metrics[f"{split}_fallback_rows_count"] = _number(
            evaluation["fallback_rows"], f"evaluation.{split}.fallback_rows"
        )
        metrics[f"{split}_fallback_rate_fraction"] = _number(
            evaluation["fallback_rate"], f"evaluation.{split}.fallback_rate"
        )
    _fare_split_params(params, "docs/handoffs/fare-baseline.md")
    return RunSpec(
        name="route_median_fare",
        reports=(reports["route_median_fare"],),
        metrics=metrics,
        params=params,
        tags={"evaluation.type": "route_median_fare_baseline"},
    )


def _fare_model(reports: dict[str, SourceReport]) -> RunSpec:
    report = reports["fare_linear_regression"].data
    metrics: dict[str, float] = {
        "eligible_rows_count": _number(
            report["eligibility"]["eligible_rows"], "eligibility.eligible_rows"
        ),
        "validation_route_median_mae_usd": _number(
            report["validation"]["baseline_mae_usd"],
            "validation.baseline_mae_usd",
        ),
        "validation_linear_regression_mae_usd": _number(
            report["validation"]["model_mae_usd"], "validation.model_mae_usd"
        ),
        "validation_scored_rows_count": _number(
            report["validation"]["model_scored_rows"],
            "validation.model_scored_rows",
        ),
        "validation_route_median_fallback_rows_count": _number(
            report["validation"]["baseline_fallback_rows"],
            "validation.baseline_fallback_rows",
        ),
        "validation_route_median_fallback_rate_fraction": _number(
            reports["route_median_fare"].data["evaluation"]["validation"][
                "fallback_rate"
            ],
            "route_median_fare.validation.fallback_rate",
        ),
        "test_route_median_mae_usd": _number(
            report["test"]["baseline_mae_usd"], "test.baseline_mae_usd"
        ),
        "test_linear_regression_mae_usd": _number(
            report["test"]["model_mae_usd"], "test.model_mae_usd"
        ),
        "test_model_minus_baseline_mae_delta_usd": _number(
            report["test"]["model_minus_baseline_mae_usd"],
            "test.model_minus_baseline_mae_usd",
        ),
        "test_scored_rows_count": _number(
            report["test"]["model_scored_rows"], "test.model_scored_rows"
        ),
        "test_route_median_fallback_rows_count": _number(
            report["test"]["baseline_fallback_rows"],
            "test.baseline_fallback_rows",
        ),
        "test_route_median_fallback_rate_fraction": _number(
            reports["route_median_fare"].data["evaluation"]["test"]["fallback_rate"],
            "route_median_fare.test.fallback_rate",
        ),
    }
    params: dict[str, str] = {
        "target": report["target"],
        "features.categorical": _param(report["features"]["categorical"]),
        "features.calendar": _param(report["features"]["calendar"]),
        "features.excluded": _param(report["features"]["excluded"]),
        "preprocessing": _param(report["preprocessing"]),
        "regressor": report["regression"]["estimator"],
        "regression.parameters": _param(report["regression"]["parameters"]),
        "requested_time_proxy": report["requested_time_proxy"],
        "recommendation": report["validation"]["recommendation"],
        "validation_same_trip_occurrences_verified": str(
            report["validation"]["same_trip_occurrences_verified"]
        ).lower(),
        "test_same_trip_occurrences_verified": str(
            report["test"]["same_trip_occurrences_verified"]
        ).lower(),
        "source.accepted_trip_batch_id": _batch_id(report["input"]["accepted_parquet"]),
        "source.zone_lookup_sha256": report["input"]["zone_lookup_sha256"],
    }
    for split in ("train", "validation", "test"):
        metrics[f"{split}_rows_count"] = _number(
            report["split_rows"][split], f"split_rows.{split}"
        )
    _fare_split_params(params, "docs/handoffs/fare-model.md")
    return RunSpec(
        name="fare_linear_regression",
        reports=(reports["route_median_fare"], reports["fare_linear_regression"]),
        metrics=metrics,
        params=params,
        tags={"evaluation.type": "fare_linear_regression_comparison"},
    )


def build_run_specs(root: Path = ROOT) -> tuple[RunSpec, ...]:
    reports = _load_reports(root)
    return (
        _weekly_demand(reports),
        _demand_model(reports),
        _fare_baseline(reports),
        _fare_model(reports),
    )


def _verify_run(client: Any, run_id: str, spec: RunSpec) -> None:
    run = client.get_run(run_id)
    if run.info.status != "FINISHED":
        raise RuntimeError(f"{spec.name}: MLflow status is {run.info.status}")
    for key, value in spec.metrics.items():
        actual = run.data.metrics.get(key)
        if actual is None or not math.isclose(
            actual, value, rel_tol=1e-12, abs_tol=1e-12
        ):
            raise RuntimeError(
                f"{spec.name}: metric readback mismatch for {key}: {actual!r} != {value!r}"
            )
    for key, value in spec.params.items():
        if run.data.params.get(key) != value:
            raise RuntimeError(f"{spec.name}: parameter readback mismatch for {key}")
    expected_tags = {
        **spec.tags,
        "import_fingerprint": spec.fingerprint,
        "imported_from_completed_evaluation": "true",
    }
    for key, value in expected_tags.items():
        if run.data.tags.get(key) != value:
            raise RuntimeError(f"{spec.name}: tag readback mismatch for {key}")
    with tempfile.TemporaryDirectory(prefix="mlflow-report-readback-") as temp_dir:
        for report in spec.reports:
            artifact_path = f"source-reports/{report.alias}/report.json"
            downloaded = Path(
                client.download_artifacts(run_id, artifact_path, temp_dir)
            )
            actual_hash = hashlib.sha256(downloaded.read_bytes()).hexdigest()
            if actual_hash != report.sha256:
                raise RuntimeError(
                    f"{spec.name}: artifact hash mismatch for {report.alias}: "
                    f"{actual_hash} != {report.sha256}"
                )
            print(
                f"ARTIFACT VERIFIED {spec.name}: {artifact_path} sha256={actual_hash}"
            )
    print(
        f"RUN VERIFIED {spec.name}: run_id={run_id}, "
        f"metrics={len(spec.metrics)}, params={len(spec.params)}, "
        f"reports={len(spec.reports)}"
    )


def import_runs(specs: tuple[RunSpec, ...], tracking_uri: str) -> None:
    try:
        from mlflow.tracking import MlflowClient
    except ImportError as error:
        raise RuntimeError(
            "MLflow is required; install the isolated requirements.mlflow.lock"
        ) from error

    client = MlflowClient(tracking_uri=tracking_uri)
    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    if experiment is None:
        experiment_id = client.create_experiment(EXPERIMENT_NAME)
    else:
        experiment_id = experiment.experiment_id

    for spec in specs:
        matches = client.search_runs(
            [experiment_id],
            filter_string=f"tags.import_fingerprint = '{spec.fingerprint}'",
            max_results=2,
        )
        if len(matches) > 1:
            raise RuntimeError(
                f"{spec.name}: duplicate runs already exist for this report set"
            )
        if matches:
            run_id = matches[0].info.run_id
            print(f"REUSED {spec.name}: run_id={run_id}")
        else:
            tags = {
                **spec.tags,
                "import_fingerprint": spec.fingerprint,
                "imported_from_completed_evaluation": "true",
            }
            run = client.create_run(experiment_id, run_name=spec.name, tags=tags)
            run_id = run.info.run_id
            try:
                for key, value in spec.params.items():
                    client.log_param(run_id, key, value)
                for key, value in spec.metrics.items():
                    client.log_metric(run_id, key, value)
                for report in spec.reports:
                    client.log_artifact(
                        run_id,
                        str(report.path),
                        artifact_path=f"source-reports/{report.alias}",
                    )
                client.set_terminated(run_id, status="FINISHED")
            except Exception:
                client.set_terminated(run_id, status="FAILED")
                raise
            print(f"CREATED {spec.name}: run_id={run_id}")
        _verify_run(client, run_id, spec)

    imported_runs = client.search_runs(
        [experiment_id],
        filter_string="tags.imported_from_completed_evaluation = 'true'",
        max_results=1000,
    )
    fingerprints = [run.data.tags.get("import_fingerprint") for run in imported_runs]
    if len(fingerprints) != len(set(fingerprints)):
        raise RuntimeError("duplicate completed-evaluation fingerprints in experiment")
    print(
        f"EXPERIMENT VERIFIED: imported_completed_evaluation_runs={len(imported_runs)}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tracking-uri",
        default=DEFAULT_TRACKING_URI,
        help="MLflow store URI (default: ignored repository-root mlflow.db)",
    )
    args = parser.parse_args(argv)
    specs = build_run_specs()
    import_runs(specs, args.tracking_uri)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
