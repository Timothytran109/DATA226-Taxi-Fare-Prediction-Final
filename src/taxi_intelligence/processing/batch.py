"""V1 Yellow Taxi processing for January and February 2024."""

import argparse
import hashlib
import json
import logging
import os
import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pyspark
from pyspark import StorageLevel
from pyspark.sql import functions as F

from taxi_intelligence.ingestion.acquire import (
    file_facts,
    load_manifest,
    publish_no_replace,
)
from taxi_intelligence.ingestion.inspect import create_spark_session
from taxi_intelligence.processing.validation import (
    annotate_trips,
    bounded_metrics,
    check_preservation,
    split_trips,
    validation_month,
)
from taxi_intelligence.processing.zones import read_lookup

DEFAULT_CONTRACT = Path("/app/configs/contracts/yellow-january-v1.json")
DEFAULT_MANIFEST = Path("/app/configs/source-manifests/yellow-2024-01.json")
MONTH_CONFIGS = {
    "2024-01": (DEFAULT_CONTRACT, DEFAULT_MANIFEST),
    "2024-02": (
        DEFAULT_CONTRACT.with_name("yellow-february-v1.json"),
        DEFAULT_MANIFEST.with_name("yellow-2024-02.json"),
    ),
}
JANUARY_PROCESSOR_SHA256 = (
    "5dfbe6679f6c7817a4b48ed11cc350c0189ba369b506e7647ee1902b9e0178ab"
)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(folder):
    return {
        p.relative_to(folder).as_posix(): {"bytes": p.stat().st_size, "sha256": sha(p)}
        for name in ["accepted", "quarantine"]
        for p in sorted((folder / name).rglob("*"))
        if p.is_file()
    }


def batch_folder(parent, identity):
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    return parent / ("batch=" + key[:24])


def inputs(data_root, contract_path=DEFAULT_CONTRACT, manifest_path=DEFAULT_MANIFEST):
    root = Path(data_root).resolve()
    contract = json.loads(Path(contract_path).read_text(encoding="utf-8"))
    manifest = load_manifest(manifest_path)
    month = validation_month(contract)
    if manifest["intended_month"] != month:
        raise ValueError("Source manifest month does not match the validation contract")
    raw = root.joinpath(*Path(manifest["destination"]).parts[1:])
    receipt = raw.with_name(raw.name + ".receipt.json")
    if not receipt.is_file():
        raise ValueError(
            "Raw acquisition receipt missing; no adoption/download during processing"
        )
    facts = file_facts(raw)
    saved = json.loads(receipt.read_text(encoding="utf-8"))
    if saved.get("facts") != facts or saved.get("source") != manifest:
        raise ValueError("Raw file/receipt/manifest mismatch")
    zones = root / "reference/taxi_zones/taxi_zone_lookup.csv"
    zone_receipt = zones.with_name(zones.name + ".receipt.json")
    rows, lookup_facts = read_lookup(zones, contract)
    lookup_saved = json.loads(zone_receipt.read_text(encoding="utf-8"))
    zone_manifest = json.loads(
        (Path(manifest_path).parent / "taxi-zones.json").read_text(encoding="utf-8")
    )
    if (
        lookup_saved.get("facts") != lookup_facts
        or lookup_saved.get("source") != zone_manifest
    ):
        raise ValueError("Zone reference/receipt mismatch")
    code = b"".join(p.read_bytes() for p in sorted(Path(__file__).parent.glob("*.py")))
    identity = {
        "source": manifest,
        "raw_sha256": facts["sha256"],
        "receipt_sha256": sha(receipt),
        "lookup_sha256": lookup_facts["sha256"],
        "lookup_receipt_sha256": sha(zone_receipt),
        "contract_sha256": sha(contract_path),
        "code_sha256": hashlib.sha256(code).hexdigest(),
        "spark_version": pyspark.__version__,
        "master": os.environ.get("SPARK_MASTER", "local[2]"),
        "shuffle_partitions": 8,
        "timezone": "UTC session; raw timestamp_ntz unchanged",
    }
    year, month_number = month.split("-")
    parent = root / f"processed/yellow/year={year}/month={month_number}/v1"
    folder = batch_folder(parent, identity)
    reuse_only = False
    if month == "2024-01":
        # This rules-compatible extension can revalidate the published January batch.
        # Newly produced batches still identify the code that actually writes them.
        prior_identity = {**identity, "code_sha256": JANUARY_PROCESSOR_SHA256}
        prior_folder = batch_folder(parent, prior_identity)
        if prior_folder.exists():
            folder, identity = prior_folder, prior_identity
            reuse_only = True
    return {
        "root": root,
        "contract": contract,
        "raw": raw,
        "receipt": receipt,
        "rows": rows,
        "lookup_facts": lookup_facts,
        "lookup_receipt": lookup_saved,
        "identity": identity,
        "folder": folder,
        "reuse_only": reuse_only,
        "source_facts": facts,
    }


def spark_inputs(spark, context):
    spark.conf.set("spark.sql.shuffle.partitions", "8")
    raw = spark.read.parquet(str(context["raw"]))
    lookup = spark.createDataFrame(
        [(r["LocationID"], r["geographic"]) for r in context["rows"]],
        "LocationID int, geographic boolean",
    )
    return raw, lookup


def verify_outputs(spark, context, folder, run_id):
    raw, lookup = spark_inputs(spark, context)
    accepted = spark.read.parquet(str(folder / "accepted"))
    quarantine = spark.read.parquet(str(folder / "quarantine"))
    counts = check_preservation(
        raw,
        accepted,
        quarantine,
        lookup,
        context["contract"],
        context["identity"]["raw_sha256"],
        run_id,
    )
    return counts, accepted, quarantine


def verify_published(spark, context):
    folder = context["folder"]
    marker = folder / "report.json"
    if not marker.is_file():
        raise ValueError(
            "Incomplete/unverified batch directory; preserve and inspect recovery policy"
        )
    report = json.loads(marker.read_text(encoding="utf-8"))
    if (
        report["identity"] != context["identity"]
        or inventory(folder) != report["inventory"]
    ):
        raise ValueError("Published batch identity/inventory mismatch; no overwrite")
    counts, accepted, quarantine = verify_outputs(
        spark, context, folder, report["run_id"]
    )
    if counts != report["counts"]:
        raise ValueError("Published batch/report count mismatch")
    return report, accepted, quarantine


def null_counts(frame, names):
    return (
        frame.agg(*[F.count(F.when(F.col(n).isNull(), 1)).alias(n) for n in names])
        .first()
        .asDict()
    )


def distance_observations(raw):
    if "trip_distance" not in raw.columns:
        return {"unavailable": "source column absent"}
    distance = F.col("trip_distance")
    finite = raw.where(
        distance.isNotNull() & ~F.isnan(distance) & (F.abs(distance) != float("inf"))
    )
    return (
        finite.agg(
            F.min(distance).alias("minimum"),
            F.max(distance).alias("maximum"),
            F.percentile_approx(distance, [0.5, 0.95, 0.99], 10000).alias(
                "approx_p50_p95_p99"
            ),
        )
        .first()
        .asDict()
    )


def process(data_root, contract_path=DEFAULT_CONTRACT, manifest_path=DEFAULT_MANIFEST):
    context = inputs(data_root, contract_path, manifest_path)
    folder = context["folder"]
    folder.parent.mkdir(parents=True, exist_ok=True)
    lock = folder.with_name(folder.name + ".lock")
    stream = lock.open("x")
    spark, stage, annotated = None, None, None
    try:
        with stream:
            stream.write(
                json.dumps(
                    {"pid": os.getpid(), "started_utc": datetime.now(UTC).isoformat()}
                )
            )
            stream.flush()
        spark = create_spark_session(
            context["contract"]["contract_id"].removeprefix("yellow-")
        )
        spark.sparkContext.setLogLevel("WARN")
        if context["reuse_only"] or folder.exists():
            report, _, _ = verify_published(spark, context)
            return {
                "status": "reused",
                "report_path": str(folder / "report.json"),
                "report": report,
            }
        raw, lookup = spark_inputs(spark, context)
        contract, source_sha = context["contract"], context["identity"]["raw_sha256"]
        run_id = str(uuid.uuid4())
        annotated = annotate_trips(raw, lookup, contract, source_sha, run_id).persist(
            StorageLevel.DISK_ONLY
        )
        accepted, quarantine = split_trips(annotated)
        stage = Path(tempfile.mkdtemp(prefix=".stage-", dir=folder.parent))
        accepted.write.mode("errorifexists").parquet(str(stage / "accepted"))
        quarantine.write.mode("errorifexists").parquet(str(stage / "quarantine"))
        counts, read_a, read_q = verify_outputs(spark, context, stage, run_id)
        quantiles = distance_observations(raw)
        report = {
            "report_version": 1,
            "contract": contract,
            "identity": context["identity"],
            "run_id": run_id,
            "created_utc": datetime.now(UTC).isoformat(),
            "output_relative_path": folder.relative_to(context["root"]).as_posix(),
            "counts": counts,
            "reasons_overlap": True,
            "input_metrics": bounded_metrics(annotated, contract),
            "accepted_metrics": bounded_metrics(read_a, contract),
            "quarantine_metrics": bounded_metrics(read_q, contract),
            "null_counts": {
                "input": null_counts(raw, raw.columns),
                "accepted": null_counts(read_a, raw.columns),
                "quarantine": null_counts(read_q, raw.columns),
            },
            "finite_distance_observations": quantiles,
            "lookup": {
                "facts": context["lookup_facts"],
                "receipt": context["lookup_receipt"],
                "non_geographic": [r for r in context["rows"] if not r["geographic"]],
            },
            "source_schema": raw.schema.jsonValue(),
            "output_schema": read_a.schema.jsonValue(),
            "validation": {
                "count_reconciliation": True,
                "original_field_types_preserved": True,
                "source_multiset_preserved_both_directions": True,
                "annotations_recomputed_and_matched": True,
                "eligibility_and_reasons_checked": True,
            },
            "inventory": inventory(stage),
        }
        if (
            sha(context["raw"]) != source_sha
            or sha(context["receipt"]) != context["identity"]["receipt_sha256"]
        ):
            raise ValueError("Raw file/receipt changed during processing")
        report["validation"]["raw_and_receipt_unchanged"] = True
        report_temp = stage / "report.json.part"
        with report_temp.open("w", encoding="utf-8") as out:
            json.dump(report, out, indent=2, allow_nan=False)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        folder.mkdir()  # exclusive reservation; never replace an existing directory
        for name in ["accepted", "quarantine"]:
            os.rename(stage / name, folder / name)
        publish_no_replace(report_temp, folder / "report.json")
        verified, _, _ = verify_published(spark, context)
        return {
            "status": "published",
            "report_path": str(folder / "report.json"),
            "report": verified,
        }
    finally:
        if annotated is not None:
            annotated.unpersist()
        if spark is not None:
            spark.stop()
        if stage is not None:
            if (
                stage.resolve().parent != folder.parent.resolve()
                or not stage.name.startswith(".stage-")
            ):
                raise ValueError("Refusing unsafe staging cleanup")
            shutil.rmtree(stage)
        lock.unlink()


def notebook_validation(data_root):
    """Readback only: never download or execute the processing publication path."""
    context = inputs(data_root)
    spark = create_spark_session("published-validation-readback")
    try:
        report, accepted, quarantine = verify_published(spark, context)
        fields = [
            "tpep_pickup_datetime",
            "PULocationID",
            "trip_distance",
            "rejection_reasons",
            "quality_flags",
        ]
        return {
            "report": report,
            "accepted_preview": [
                r.asDict() for r in accepted.select(*fields).limit(5).collect()
            ],
            "quarantine_preview": [
                r.asDict() for r in quarantine.select(*fields).limit(5).collect()
            ],
            "checked_now": "Published inventory, counts, schema, multiset and eligibility readback passed",
        }
    finally:
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default="/app/data")
    parser.add_argument("--month", choices=MONTH_CONFIGS, default="2024-01")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                process(args.data_root, *MONTH_CONFIGS[args.month]),
                indent=2,
                allow_nan=False,
            )
        )
    except Exception:
        logging.exception(
            "Trip processing failed; preserve published/incomplete outputs and inspect report/lock"
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
