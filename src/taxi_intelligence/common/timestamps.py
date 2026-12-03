"""Timezone-safe Spark timestamp literals.

``F.lit(datetime(...))`` converts a naive Python datetime using the *process*
timezone, which shifts month boundaries on any machine that is not set to UTC.
Building the literal from a wall-clock string and casting it to
``timestamp_ntz`` keeps the value exactly as written, whatever the timezone.
"""

from __future__ import annotations

from datetime import datetime

from pyspark.sql import Column
from pyspark.sql import functions as F


def ntz_literal(moment: datetime) -> Column:
    """Return ``moment`` as a Spark ``timestamp_ntz`` literal, unshifted."""
    return F.lit(moment.strftime("%Y-%m-%d %H:%M:%S")).cast("timestamp_ntz")
