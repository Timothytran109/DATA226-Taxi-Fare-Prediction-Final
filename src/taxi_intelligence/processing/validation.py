"""Version-one pickup eligibility; preserve all source row occurrences."""

from pyspark.sql import functions as F
from pyspark.sql.types import IntegralType, TimestampNTZType

ADDED = [
    "rejection_reasons",
    "quality_flags",
    "pickup_zone_status",
    "source_sha256",
    "validation_contract",
    "validation_run_id",
]
CONTRACT_WINDOWS = {
    "yellow-january-trip-validation": ("2024-01-01", "2024-02-01"),
    "yellow-february-trip-validation": ("2024-02-01", "2024-03-01"),
}


def validation_month(contract):
    start, end = contract["pickup_start"], contract["pickup_end"]
    if (
        contract["version"] != 1
        or contract["pickup_type"] != "timestamp_ntz"
        or CONTRACT_WINDOWS.get(contract["contract_id"]) != (start, end)
    ):
        raise ValueError("Unsupported validation contract or pickup window")
    return start[:7]


def validate_lookup_frame(lookup):
    if (
        lookup.where(F.col("LocationID").isNull() | F.col("geographic").isNull())
        .limit(1)
        .count()
    ):
        raise ValueError("Lookup keys/classification cannot be null")
    if lookup.groupBy("LocationID").count().where("count > 1").limit(1).count():
        raise ValueError("Duplicate lookup key; join multiplication forbidden")


def annotate_trips(trips, lookup, contract, source_sha, run_id):
    validation_month(contract)
    if set(trips.columns) & set(ADDED + ["_tlc_geo"]):
        raise ValueError("Source columns collide with validation metadata")
    if not isinstance(trips.schema["tpep_pickup_datetime"].dataType, TimestampNTZType):
        raise ValueError(
            "Pickup timestamp must be timestamp_ntz; no implicit timezone conversion"
        )
    if not isinstance(trips.schema["PULocationID"].dataType, IntegralType):
        raise ValueError("Pickup zone must have integral source type")
    validate_lookup_frame(lookup)
    joined = (
        trips.alias("trips")
        .join(
            F.broadcast(lookup).alias("zones"),
            F.col("trips.PULocationID") == F.col("zones.LocationID"),
            "left",
        )
        .select("trips.*", F.col("zones.geographic").alias("_tlc_geo"))
    )
    pickup, zone = F.col("tpep_pickup_datetime"), F.col("PULocationID")
    status = (
        F.when(zone.isNull(), "missing")
        .when(F.col("_tlc_geo").isNull(), "unmapped")
        .when(~F.col("_tlc_geo"), "non_geographic")
        .otherwise("geographic")
    )
    joined = joined.withColumn("pickup_zone_status", status)
    rules = {
        "PICKUP_TIMESTAMP_MISSING": pickup.isNull(),
        "PICKUP_OUTSIDE_MONTH": (pickup < F.lit(contract["pickup_start"]))
        | (pickup >= F.lit(contract["pickup_end"])),
        "PICKUP_ZONE_MISSING": F.col("pickup_zone_status") == "missing",
        "PICKUP_ZONE_UNMAPPED": F.col("pickup_zone_status") == "unmapped",
        "PICKUP_ZONE_NON_GEOGRAPHIC": F.col("pickup_zone_status") == "non_geographic",
    }
    distance = (
        F.col("trip_distance")
        if "trip_distance" in trips.columns
        else F.lit(None).cast("double")
    )
    dropoff = (
        F.col("tpep_dropoff_datetime")
        if "tpep_dropoff_datetime" in trips.columns
        else F.lit(None).cast("timestamp_ntz")
    )
    quality = {
        "DISTANCE_ZERO": distance == 0,
        "DISTANCE_NEGATIVE": distance < 0,
        "DISTANCE_MISSING": distance.isNull(),
        "DISTANCE_NON_FINITE": F.isnan(distance)
        | (F.abs(distance) == F.lit(float("inf"))),
        "DROPOFF_MISSING": dropoff.isNull(),
        "DROPOFF_BEFORE_PICKUP": dropoff < pickup,
    }

    def reasons(mapping, names):
        return F.filter(
            F.array(*[F.when(mapping[n], F.lit(n)) for n in names]),
            lambda x: x.isNotNull(),
        )

    return (
        joined.withColumn(
            "rejection_reasons", reasons(rules, contract["rejection_reasons"])
        )
        .withColumn("quality_flags", reasons(quality, contract["quality_flags"]))
        .withColumn("source_sha256", F.lit(source_sha))
        .withColumn(
            "validation_contract",
            F.lit(f"{contract['contract_id']}:v{contract['version']}"),
        )
        .withColumn("validation_run_id", F.lit(run_id))
        .drop("_tlc_geo")
        .select(*trips.columns, *ADDED)
    )


def split_trips(annotated):
    return (
        annotated.where(F.size("rejection_reasons") == 0),
        annotated.where(F.size("rejection_reasons") > 0),
    )


def check_preservation(raw, accepted, quarantine, lookup, contract, source_sha, run_id):
    original = raw.columns
    for frame in [accepted, quarantine]:
        if frame.columns != original + ADDED:
            raise ValueError("Published output column/order mismatch")
        if any(frame.schema[n].dataType != raw.schema[n].dataType for n in original):
            raise ValueError("Source data types changed")
    a, q, total = accepted.count(), quarantine.count(), raw.count()
    if a + q != total:
        raise ValueError("Accepted + quarantine does not reconcile to input")
    combined = accepted.unionByName(quarantine)
    values = combined.select(*original)
    if raw.exceptAll(values).limit(1).count() or values.exceptAll(raw).limit(1).count():
        raise ValueError("Input/output source-row multisets differ")
    # Re-evaluate every annotation from preserved originals, including eligibility.
    expected = annotate_trips(values, lookup, contract, source_sha, run_id)
    if (
        combined.exceptAll(expected).limit(1).count()
        or expected.exceptAll(combined).limit(1).count()
    ):
        raise ValueError(
            "Published reason/quality/provenance metadata disagrees with contract"
        )
    if accepted.where(F.size("rejection_reasons") != 0).limit(1).count():
        raise ValueError("Accepted rows contain rejection reasons")
    if quarantine.where(F.size("rejection_reasons") == 0).limit(1).count():
        raise ValueError("Quarantine contains reason-free rows")
    return {"input": total, "accepted": a, "quarantined": q}


def bounded_metrics(frame, contract):
    def counts(column, names):
        result = frame.agg(
            *[F.count(F.when(F.array_contains(column, n), 1)).alias(n) for n in names]
        ).first()
        return result.asDict()

    statuses = dict.fromkeys(["geographic", "non_geographic", "missing", "unmapped"], 0)
    statuses.update(
        {
            r["pickup_zone_status"]: r["count"]
            for r in frame.groupBy("pickup_zone_status").count().collect()
        }
    )
    # These IDs are matched lookup categories, bounded by the 5000-key reference limit.
    non_geographic = (
        frame.where("pickup_zone_status = 'non_geographic'")
        .groupBy("PULocationID")
        .count()
        .limit(5001)
        .collect()
    )
    if len(non_geographic) > 5000:
        raise ValueError("Non-geographic lookup metrics exceed bounded reference size")
    return {
        "rejections": counts("rejection_reasons", contract["rejection_reasons"]),
        "quality_flags": counts("quality_flags", contract["quality_flags"]),
        "zone_statuses": statuses,
        "non_geographic_location_counts": {
            str(r["PULocationID"]): r["count"] for r in non_geographic
        },
    }
