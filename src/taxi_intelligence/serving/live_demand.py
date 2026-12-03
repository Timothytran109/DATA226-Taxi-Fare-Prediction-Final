"""Live next-hour demand prediction from the exported Spark linear regression.

``models/export_live_demand.py`` reads the trained Spark MLlib pipeline
(one-hot hour/day + VectorAssembler + LinearRegression) and writes its weights,
the 2023 zone-hour profile it was trained with, and recent recorded zone-hour
pickups to ``demand/live-model.json``. This module recomputes the prediction
at request time with the same arithmetic Spark uses:

    pickups = intercept
              + w1*lag_1h + w24*lag_24h + w168*lag_168h + wm*zone_hour_mean
              + hour_of_day weight + day_of_week weight

and clips it at zero, exactly as the training job does. The exporter checks the
result against every saved Spark batch prediction before writing the file.

Feature encodings match ``fullspan_train.build_zone_hour_grid``: hours are
counted from 1970-01-01 on the wall clock, ``hour_of_day = hour % 24`` and
``day_of_week = (day + 4) % 7`` (0 = Sunday). The one-hot encoders drop their
last category (hour 23, Saturday), whose weight is therefore zero.
"""

from __future__ import annotations

from datetime import datetime

EPOCH = datetime(1970, 1, 1)
EPOCH_DAY_OFFSET = 4
LAGS = {"lag_1h": 1, "lag_24h": 24, "lag_168h": 168}
DAY_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def hour_index(moment: datetime) -> int:
    """Hours since 1970-01-01 for a naive wall-clock hour."""
    return int((moment - EPOCH).total_seconds() // 3600)


def hour_of_day(index: int) -> int:
    return index % 24


def day_of_week(index: int) -> int:
    return (index // 24 + EPOCH_DAY_OFFSET) % 7


class LiveDemandModel:
    def __init__(self, spec: dict):
        self.spec = spec
        self.intercept = float(spec["intercept"])
        self.numeric = {name: float(value) for name, value in spec["numeric_weights"].items()}
        self.hour_weights = [float(w) for w in spec["hour_of_day_weights"]]
        self.day_weights = [float(w) for w in spec["day_of_week_weights"]]
        self.profile = {int(zone): [float(v) for v in values] for zone, values in spec["zone_hour_mean"].items()}
        history = spec["history"]
        self.history_start = hour_index(datetime.fromisoformat(history["first_hour"]))
        self.history = {int(zone): counts for zone, counts in history["counts"].items()}
        self.history_hours = int(history["hours"])

    def has_zone(self, zone_id: int) -> bool:
        return zone_id in self.profile

    def recorded(self, zone_id: int, index: int) -> float | None:
        offset = index - self.history_start
        counts = self.history.get(zone_id)
        if counts is None or not 0 <= offset < len(counts):
            return None
        return float(counts[offset])

    def inputs(self, zone_id: int, index: int, overrides: dict[str, float | None] | None = None) -> dict:
        """Model inputs for one zone-hour; user values replace recorded lags."""
        overrides = overrides or {}
        values, sources = {}, {}
        for name, lag in LAGS.items():
            given = overrides.get(name)
            if given is not None:
                values[name], sources[name] = float(given), "user"
            else:
                values[name], sources[name] = self.recorded(zone_id, index - lag), "recorded"
        values["zone_hour_mean"] = self.profile[zone_id][hour_of_day(index)]
        sources["zone_hour_mean"] = "2023 profile"
        return {"values": values, "sources": sources, "hour_of_day": hour_of_day(index), "day_of_week": day_of_week(index)}

    def predict(self, values: dict[str, float], hour: int, day: int) -> tuple[float, float, dict[str, float]]:
        """Returns (prediction clipped at 0, raw prediction, per-term contributions)."""
        contributions = {name: self.numeric[name] * values[name] for name in self.numeric}
        contributions["hour_of_day"] = self.hour_weights[hour] if hour < len(self.hour_weights) else 0.0
        contributions["day_of_week"] = self.day_weights[day] if day < len(self.day_weights) else 0.0
        contributions["intercept"] = self.intercept
        raw = sum(contributions.values())
        return max(raw, 0.0), raw, contributions
