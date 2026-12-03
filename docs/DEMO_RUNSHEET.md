# Demo run-sheet — NYC Taxi Intelligence (DATA 226, Group 6)

Live demo script for the final presentation, using the **full-span models** trained on all of 2023, validated on January 2024 and tested on February 2024 ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)). Every number here comes from [Final results](FINAL_RESULTS.md) or was read from the running API on 2026-12-03. Target length: **7 minutes**. The demo only needs to illustrate the value; if one piece misbehaves, move on.

The dashboard has **four tabs**: Demand forecast, Live prediction, Fare estimate and Model scorecard. The task request named three; Live prediction was added in PR #8.

---

## Pre-flight checklist

- [ ] `artifacts/fullspan-2023/` is present: 93 files, 6,212,215 bytes, including `demand/live-model.json`.
- [ ] Virtual environments `.venv` (API lock) and `.venv-ui` (UI lock) are installed; see the [Runbook](RUNBOOK.md#environments).
- [ ] **API started first**, then the dashboard, both freshly started on the current `main`. An API older than the dashboard shows `404 Not Found`.
- [ ] Browser tabs: `127.0.0.1:8503` (dashboard), `127.0.0.1:8010/docs` (API), `127.0.0.1:5001` (MLflow, optional).
- [ ] The deck is open on the architecture slide.

### Launch commands (macOS; on Windows use `.venv\Scripts\python.exe`)

```bash
# Terminal 1 — API on port 8010
PYTHONPATH=src .venv/bin/python -m taxi_intelligence.serving.fullspan_app

# Terminal 2 — dashboard on port 8503
TAXI_FULLSPAN_API_BASE_URL=http://127.0.0.1:8010 PYTHONPATH=src .venv-ui/bin/python \
  -m streamlit run src/taxi_intelligence/dashboard/fullspan_app.py --server.port 8503 --server.address 127.0.0.1

# Terminal 3 (optional) — MLflow UI on port 5001
.venv-mlflow/bin/mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5001
```

API routes (from [`serving/fullspan_app.py`](../src/taxi_intelligence/serving/fullspan_app.py)): `GET /health`, `GET /fullspan/summary`, `GET /fullspan/zones`, `GET /fullspan/demand/forecast`, `GET /fullspan/demand/day`, `GET /fullspan/demand/profile`, `GET /fullspan/demand/live`, `POST /fullspan/fare/estimate`.

---

## The 7-minute run (what to click → what to say)

### 1. Framing — 0:30
> "NYC Taxi Intelligence: Spark end to end. It forecasts next-hour taxi pickups for each of 263 zones and estimates trip fares, trained on all of 2023 and tested on February 2024, a month the models never saw."

### 2. Data and Spark processing — 1:00 (deck slide or the dashboard header)
> "Fourteen months of NYC TLC Yellow Taxi data: 44.3 million trips, 6.37 GB decoded in memory. Spark cleans every trip. 43.9 million are accepted and 411,066 are quarantined with a reason, mostly pickups outside a real taxi zone. Training uses only 2023, January 2024 validates and February 2024 tests, and we checked that nothing from 2024 leaks into training."

### 3. Model scorecard tab — 1:00
- Show both tables (validation January, test February).
> "Demand: linear regression has the lowest error, 3.499 pickups per zone-hour on February, beating the weekly baseline's 3.680. Fare: the 2023 route median, at $2.95 per trip, beats linear regression at $6.33. January validation picks the same winners, so those are the models we serve."

### 4. Demand forecast tab — 1:30
- Midtown Center, **Wednesday Feb 14, 2024, hour 18** → actual **561**, predicted **571**, weekly baseline 611.
- Switch to JFK Airport, hour **8** → actual **93**, predicted **100**.
> "Each forecast uses only what was known before that hour: the last hour, the same hour yesterday and last week, and the zone's typical 2023 level. The chart covers the whole day, and there are 183,048 of these forecasts across February."

### 5. Live prediction tab — 1:00
- Same Midtown hour → live **571**; *Spark batch prediction 570.58, difference 0.000000*.
- Change "Pickups in the previous hour" from **622** to **800** → the forecast becomes **653** with a new computed-at time.
> "The API recomputes the forecast on every change from the trained model's weights, and it matches Spark exactly. The bars show what drives it: mostly the previous hour."

### 6. Fare estimate tab — 0:30
- JFK Airport → Midtown Center → **$70.00**.
> "That's NYC's flat airport fare. The route median learned it from the 2023 trips."

### 7. Deployment and reproducibility — 1:00
- `127.0.0.1:8010/docs` → `GET /fullspan/demand/live` → Try it out (zone 161, `2024-02-14T18:00:00`) → Execute.
- MLflow → experiment *DATA 226 full-span training (2023 -> 2024)* → two runs with parameters and metrics.
> "FastAPI serves both models, MLflow tracks both training runs, and every environment is hash-pinned. The pipeline image pins Spark, Python and Java."

### 8. Conclusion and future work — 0:30
> "Simple, well-built baselines are strong. Linear regression adds a 4.9% demand improvement, and route medians halve the fare error of linear regression. Next: replaying the final models through Kafka, scheduled retraining, and handling busy zones and special events better."

---

## If something breaks

| Problem | Fallback |
|---|---|
| Dashboard shows `404 Not Found` | The API is older than the dashboard: restart Terminal 1, then refresh |
| Live prediction tab errors (`503`) | `demand/live-model.json` is missing; demo the Demand forecast tab instead |
| API down | Walk the Model scorecard numbers from the deck or [Final results](FINAL_RESULTS.md) |
| MLflow won't open | Say it; the metrics are identical to the Model scorecard |

---

## Key numbers (for Q&A)

| Metric | Value |
|---|---|
| Months / trips | 14 months (2023-01 to 2024-02); 44,282,376 raw → 43,871,310 accepted (411,066 quarantined) |
| Size | 6.37 GB decoded in memory; 1.19 GB as uncompressed Parquet column chunks; 0.74 GB on disk ([§1](FINAL_RESULTS.md#1-dataset)) |
| Training rows (2023) | Fare 37,292,788 trips; demand 2,259,696 zone-hours (263 zones) |
| Test size (Feb 2024) | Demand 183,048 zone-hours; fare 2,937,684 trips |
| Demand test MAE | Linear **3.499** (served) · weekly 3.680 · GBT 3.768 · previous-hour 4.494 |
| Fare test MAE | Route median **$2.952** (served) · linear $6.333 |
| Improvement vs baseline (test) | Demand −0.181 (−4.91%) · fare −$3.381 (−53.38%) |
| Why GBT loses | Default `maxBins` 32: splits stop at about 166 pickups, so it under-predicts the busiest zones ([§6](FINAL_RESULTS.md#6-gbt-sanity-check)) |
| Live vs Spark | Live recomputation matches all 378,720 saved predictions within 2.3 × 10⁻¹³ |
| Tests | 84 unit tests, OK ([§10](FINAL_RESULTS.md#10-tests)) |
| Where it misses | Midtown, Sun Feb 11 2024, 18:00: predicted 269, actual 192. Likely the Super Bowl evening, an event the model cannot know; this explanation is not verified |

The earlier January-bundle run-sheet (combined app on port 8000, two dashboards, Kafka replay step) is preserved in Git history at commit `4ce571a`.
