"""Read-only chart summaries with small, bounded driver results."""

from pyspark.sql import functions as F


def chart_summaries(frame, month, *, distance_limit=20.0, bin_width=0.5):
    if distance_limit <= 0 or bin_width <= 0 or distance_limit / bin_width > 200:
        raise ValueError("Use positive chart bounds and at most 200 bins")
    year, number = map(int, month.split("-"))
    following = f"{year + (number == 12):04d}-{number % 12 + 1:02d}-01"
    pickup = F.col("tpep_pickup_datetime")
    january = frame.where(
        (pickup >= F.lit(month + "-01")) & (pickup < F.lit(following))
    )
    daily = (
        january.groupBy(F.to_date(pickup).alias("date"))
        .count()
        .orderBy("date")
        .collect()
    )
    distance = F.col("trip_distance")
    invalid = (
        distance.isNull() | F.isnan(distance) | (F.abs(distance) == F.lit(float("inf")))
    )
    category = (
        F.when(invalid, "null_or_nonfinite")
        .when(distance < 0, "below_zero")
        .when(distance > distance_limit, "above_limit")
        .otherwise("plotted")
    )
    categories = {
        row["category"]: row["count"]
        for row in frame.groupBy(category.alias("category")).count().collect()
    }
    plotted = frame.where(~invalid & (distance >= 0) & (distance <= distance_limit))
    bins = int(distance_limit / bin_width)
    index = F.least(F.floor(distance / bin_width).cast("int"), F.lit(bins - 1))
    histogram = {
        row["bin"]: row["count"]
        for row in plotted.groupBy(index.alias("bin")).count().collect()
    }
    preview_fields = [
        "tpep_pickup_datetime",
        "PULocationID",
        "DOLocationID",
        "trip_distance",
        "fare_amount",
    ]
    preview = [row.asDict() for row in frame.select(*preview_fields).limit(5).collect()]
    return {
        "daily": [row.asDict() for row in daily],
        "distance_categories": categories,
        "histogram": [histogram.get(i, 0) for i in range(bins)],
        "preview": preview,
        "distance_limit": distance_limit,
        "bin_width": bin_width,
    }
