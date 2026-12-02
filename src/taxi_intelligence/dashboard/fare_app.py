import os
from datetime import date, datetime, time

import streamlit as st

from taxi_intelligence.dashboard.fare_client import (
    FareAPIError,
    request_fare_estimate,
)

st.set_page_config(page_title="NYC Taxi Fare Estimator")
st.title("NYC Taxi Fare Estimator")
st.caption(
    "Estimate a pre-trip metered fare from the planned pickup details. "
    "Requested pickup time is accepted but does not affect the route-median estimate."
)

with st.form("fare_estimator"):
    pickup_zone_id = st.number_input(
        "Pickup zone ID",
        min_value=1,
        value=1,
        step=1,
    )
    dropoff_zone_id = st.number_input(
        "Drop-off zone ID",
        min_value=1,
        value=1,
        step=1,
    )
    requested_pickup_date = st.date_input(
        "Requested pickup date",
        value=date.today(),
    )
    requested_pickup_time = st.time_input(
        "Requested pickup time",
        value=time(12, 0),
    )
    submitted = st.form_submit_button("Estimate fare")

if submitted:
    requested_pickup = datetime.combine(
        requested_pickup_date,
        requested_pickup_time,
    )
    api_base_url = os.getenv("TAXI_FARE_API_BASE_URL", "http://127.0.0.1:8000")
    try:
        estimate = request_fare_estimate(
            api_base_url,
            int(pickup_zone_id),
            int(dropoff_zone_id),
            requested_pickup,
        )
    except FareAPIError as exc:
        st.error(f"Could not estimate fare: {exc}")
    else:
        st.metric(
            "Estimated metered fare",
            f"${estimate.estimated_fare_usd:.2f} USD",
        )
        st.caption(f"Estimator: {estimate.estimator}")
        if estimate.used_overall_median:
            st.info("This route was not in training; the overall median was used.")
