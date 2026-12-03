"""Streamlit demo for the models trained on the full 14-month dataset (~6.4 GB).

Calls the full-span demo API (``serving/fullspan_app.py``) and shows held-out
February 2024 demand forecasts next to what actually happened, fare estimates
from the 2023 route medians, and the model scorecard.

    TAXI_FULLSPAN_API_BASE_URL=http://127.0.0.1:8010 PYTHONPATH=src \
      .venv-ui/bin/python -m streamlit run src/taxi_intelligence/dashboard/fullspan_app.py --server.port 8503
"""

from __future__ import annotations

import os
from datetime import date

import altair as alt
import pandas as pd
import requests
import streamlit as st

API = os.getenv("TAXI_FULLSPAN_API_BASE_URL", "http://127.0.0.1:8010").rstrip("/")
# A small, recognisable subset of zones for the live demo; all 263 stay available.
FOCUS_ZONES = [161, 237, 230, 132, 138]
TEST_FIRST, TEST_LAST = date(2024, 2, 1), date(2024, 2, 29)
LABELS = {
    "actual": "Actual pickups",
    "linear_regression": "Linear regression (served)",
    "weekly_baseline": "Weekly baseline",
    "previous_hour": "Previous-hour baseline",
    "gbt": "Gradient-boosted trees",
}
# Actual = solid dark line; served model = strong orange; baseline = muted grey.
SERIES_COLORS = {
    LABELS["actual"]: "#1f2937",
    LABELS["linear_regression"]: "#e8590c",
    LABELS["weekly_baseline"]: "#9ca3af",
}


def get(path: str, **params):
    response = requests.get(f"{API}{path}", params=params, timeout=10)
    response.raise_for_status()
    return response.json()


@st.cache_data(ttl=600)
def summary():
    return get("/fullspan/summary")


@st.cache_data(ttl=600)
def zones():
    return get("/fullspan/zones")


st.set_page_config(page_title="NYC Taxi Intelligence — 6.4 GB models", layout="wide")
st.title("NYC Taxi Intelligence — models trained on 6.4 GB")

try:
    info, zone_list = summary(), zones()
except requests.RequestException as error:
    st.error(f"Cannot reach the full-span API at {API}: {error}")
    st.stop()

data, fare, demand = info["dataset"], info["fare"], info["demand"]
st.caption(
    f"Trained on **all of 2023** from a {data['month_count']}-month NYC TLC Yellow Taxi dataset "
    f"({data['months'][0]} to {data['months'][-1]}). Validated on January 2024 and tested on "
    "**February 2024 — data the models never saw**."
)

col1, col2, col3, col4 = st.columns(4)
col1.metric("Dataset", f"{data['raw_rows'] / 1e6:.1f}M trips", f"{(data.get('uncompressed_bytes') or 0) / 1e9:.2f} GB uncompressed", delta_color="off", delta_arrow="off")
col2.metric("Training data (2023)", f"{fare['train_rows'] / 1e6:.1f}M trips", f"{demand['train_rows'] / 1e6:.2f}M zone-hours", delta_color="off", delta_arrow="off")
weekly, linear = demand["test"]["weekly_baseline_pred"]["mae"], demand["test"]["linear_regression_pred"]["mae"]
col3.metric("Demand error, Feb 2024", f"{linear:.2f} pickups", f"{linear - weekly:+.2f} vs weekly baseline", delta_color="inverse")
route, regression = fare["test"]["route_median_pred"]["mae"], fare["test"]["linear_regression_pred"]["mae"]
col4.metric("Fare error, Feb 2024", f"${route:.2f}", f"{route - regression:+.2f} vs linear regression", delta_color="inverse")

names = {z["zone_id"]: f"{z['zone']} ({z['borough']})" for z in zone_list}
demand_tab, fare_tab, score_tab = st.tabs(["Demand forecast", "Fare estimate", "Model scorecard"])

with demand_tab:
    left, right = st.columns([1, 3])
    with left:
        show_all = st.toggle("Show all 263 zones", value=False)
        options = sorted(names) if show_all else [z for z in FOCUS_ZONES if z in names]
        zone_id = st.selectbox("Taxi zone", options, format_func=lambda z: names[z])
        day = st.date_input("Day (February 2024, held out)", value=date(2024, 2, 14), min_value=TEST_FIRST, max_value=TEST_LAST)
        hour = st.slider("Hour", 0, 23, 18)
    result = get("/fullspan/demand/day", zone_id=zone_id, day=day.isoformat())
    rows = result["hours"]
    chosen = rows[hour]
    predicted = chosen["predictions"]["linear_regression"]
    with left:
        st.metric(f"Actual pickups at {hour:02d}:00", f"{chosen['actual_pickups']:.0f}")
        st.metric(
            "Predicted (linear regression)",
            f"{predicted:.0f}",
            f"{predicted - chosen['actual_pickups']:+.0f} vs actual",
            delta_color="off",
            delta_arrow="off",
        )
        st.caption(f"Weekly baseline said {chosen['predictions']['weekly_baseline']:.0f}.")
    with right:
        frame = pd.DataFrame(
            [
                {"hour": int(r["target_hour"][11:13]), "series": LABELS[name], "pickups": value}
                for r in rows
                for name, value in [("actual", r["actual_pickups"]), *[(m, r["predictions"][m]) for m in ("linear_regression", "weekly_baseline")]]
            ]
        )
        chart = (
            alt.Chart(frame)
            .mark_line(point=True)
            .encode(
                x=alt.X("hour:Q", title="Hour of day", scale=alt.Scale(domain=[0, 23], nice=False)),
                y=alt.Y("pickups:Q", title="Pickups in the hour"),
                color=alt.Color(
                    "series:N",
                    title=None,
                    legend=alt.Legend(orient="top"),
                    scale=alt.Scale(domain=list(SERIES_COLORS), range=list(SERIES_COLORS.values())),
                ),
                strokeDash=alt.condition(alt.datum.series == LABELS["actual"], alt.value([1, 0]), alt.value([5, 3])),
                tooltip=["hour", "series", alt.Tooltip("pickups:Q", format=".0f")],
            )
            .properties(height=360, title=f"{names[zone_id]} — {day:%A, %B %-d, %Y}")
        )
        rule = alt.Chart(pd.DataFrame({"hour": [hour]})).mark_rule(color="gray", opacity=0.4).encode(x="hour:Q")
        st.altair_chart(chart + rule, width="stretch")
        day_mae = pd.DataFrame(
            [
                {"Model": LABELS[name], "Average error that day (pickups)": f"{value:.1f}"}
                for name, value in sorted(result["day_mae"].items(), key=lambda item: item[1])
            ]
        )
        st.dataframe(day_mae, hide_index=True, width="stretch")

with fare_tab:
    ids = sorted(names)
    a, b = st.columns(2)
    pickup = a.selectbox("Pickup zone", ids, index=ids.index(132) if 132 in ids else 0, format_func=lambda z: names[z])
    dropoff = b.selectbox("Drop-off zone", ids, index=ids.index(161) if 161 in ids else 0, format_func=lambda z: names[z])
    if st.button("Estimate fare", type="primary"):
        response = requests.post(
            f"{API}/fullspan/fare/estimate",
            json={"pickup_zone_id": int(pickup), "dropoff_zone_id": int(dropoff)},
            timeout=10,
        )
        if response.ok:
            estimate = response.json()
            st.metric("Estimated metered fare", f"${estimate['estimated_fare_usd']:.2f}")
            if estimate["used_overall_median"]:
                st.info("This route never appeared in 2023, so the overall 2023 median fare is used.")
            else:
                st.caption("Median metered fare for this route across all of 2023.")
        else:
            st.error(f"Could not estimate the fare: {response.text}")

with score_tab:
    def scorecard(task: dict, models: list[str], unit: str):
        return pd.DataFrame(
            [
                {
                    "Model": LABELS.get(m.removesuffix("_pred"), m.removesuffix("_pred").replace("_", " ").title()),
                    f"Validation, Jan 2024 ({unit})": f"{task['validation'][m]['mae']:.3f}",
                    f"Test, Feb 2024 ({unit})": f"{task['test'][m]['mae']:.3f}",
                }
                for m in models
            ]
        )

    st.subheader("Demand — average error in pickups per zone-hour (lower is better)")
    st.dataframe(
        scorecard(demand, ["weekly_baseline_pred", "previous_hour_pred", "linear_regression_pred", "gbt_pred"], "pickups"),
        hide_index=True,
        width="stretch",
    )
    st.subheader("Fare — average error in dollars per trip (lower is better)")
    fare_table = scorecard(fare, ["route_median_pred", "linear_regression_pred"], "USD")
    fare_table["Model"] = ["Route median (served)", "Linear regression"]
    st.dataframe(fare_table, hide_index=True, width="stretch")
    st.caption(
        f"{data['raw_rows']:,} raw trips; {data['accepted_rows']:,} accepted after the project's pickup rules "
        f"({data['quarantined_rows']:,} quarantined with reasons). Training: {info['split']['train']}."
    )
