"""Synthetic local-Spark checks; never read or modify raw taxi data."""

import argparse
import logging
import os
import platform
import re
import subprocess
import tempfile
from importlib.metadata import version
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

import taxi_intelligence

LOG = logging.getLogger(__name__)
OUTPUT = Path("/app/data/_smoke/pipeline.parquet")
EXPECTED = [(2, 20), (3, 30)]


def check_rows(frame):
    actual = [tuple(row) for row in frame.orderBy("id").collect()]
    if actual != EXPECTED:
        raise RuntimeError(f"Unexpected synthetic result: {actual!r}")


def check_mounts():
    # Create/delete only unique permission probes in dedicated synthetic locations.
    for directory in [OUTPUT.parent, Path("/app/artifacts/_smoke")]:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=directory) as probe:
            probe.write(b"synthetic mount permission check\n")
            probe.flush()
        LOG.info("Writable mount verified as uid=%s: %s", os.getuid(), directory)


def run(read_only=False):
    master = os.environ.get("SPARK_MASTER", "local[2]")
    if not re.fullmatch(r"local\[[1-9][0-9]*\]", master):
        raise ValueError("SPARK_MASTER must be local[N] with a positive CPU count")
    LOG.info(
        "Package %s loaded from %s",
        version("taxi-intelligence"),
        taxi_intelligence.__file__,
    )
    LOG.info("Python %s", platform.python_version())
    java = subprocess.run(
        ["java", "-version"], capture_output=True, text=True, check=True
    )
    LOG.info("Java: %s", java.stderr.strip() or java.stdout.strip())
    spark = None
    try:
        spark = (
            SparkSession.builder.master(master)
            .appName("taxi-pipeline-smoke")
            .config("spark.ui.enabled", "false")
            .config("spark.sql.shuffle.partitions", "2")
            .config("spark.driver.host", "127.0.0.1")
            .config("spark.driver.bindAddress", "127.0.0.1")
            .getOrCreate()
        )
        spark.sparkContext.setLogLevel("WARN")
        LOG.info("Spark %s started with %s", spark.version, master)
        if not read_only:
            check_mounts()
            synthetic = spark.createDataFrame(
                [(1, 10), (2, 20), (3, 30)], "id long, value long"
            )
            transformed = synthetic.filter(F.col("id") >= 2)
            check_rows(transformed)
            # Constant, dedicated synthetic output only; never overwrite data/raw.
            transformed.write.mode("overwrite").parquet(str(OUTPUT))
        check_rows(spark.read.parquet(str(OUTPUT)))
        LOG.info("Parquet %s verified: %s", OUTPUT, EXPECTED)
    finally:
        if spark is not None:
            spark.stop()
            LOG.info("Spark stopped cleanly")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="Verify persisted output without writing",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    try:
        run(read_only=args.read_only)
    except Exception:
        LOG.exception("Pipeline smoke check failed")
        return 1
    LOG.info("Pipeline smoke check passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
