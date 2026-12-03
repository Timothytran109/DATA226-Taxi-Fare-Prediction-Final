# Demo run-sheet — NYC Taxi Intelligence (DATA 226, Group 6)

Live demo script for the final presentation. Target length: **~8–10 minutes**.
The demo only needs to *illustrate the value* of the project — it does not have
to run every component. If one piece misbehaves, move on; the dashboards and
results carry the story.

The demo runs on the **verified January bundle** (`data226-verified-bundle.zip`),
not on a fresh pipeline run — the pinned stages use exact input checksums, so a
re-download cannot reproduce the demo. Extract the bundle into `data/` and
`artifacts/` first.

---

## Pre-flight checklist (before presenting)

- [ ] Verified bundle extracted into `data/` and `artifacts/` (`ls artifacts/` shows `demand-model`, `fare-serving`, etc.)
- [ ] Three terminals running: API (8000), fare dashboard (8501), demand dashboard (8502)
- [ ] Browser tabs open: `127.0.0.1:8000/docs` · `127.0.0.1:8502` (demand) · `127.0.0.1:8501` (fare)
- [ ] Kafka replay ready (`compose.replay.yaml`) **or** the saved replay comparison open as a fallback
- [ ] Optional: MLflow UI tab open
- [ ] Deck open to the architecture slide

### Launch commands (macOS)

```bash
# one-time setup
python3.12 -m venv .venv     && .venv/bin/python    -m pip install --require-hashes -r requirements.api.lock
python3.12 -m venv .venv-ui  && .venv-ui/bin/python -m pip install --require-hashes -r requirements.ui.lock

# Terminal 1 — API  (http://127.0.0.1:8000/docs)
PYTHONPATH=src .venv/bin/python -m taxi_intelligence.serving.app

# Terminal 2 — fare dashboard
TAXI_FARE_API_BASE_URL=http://127.0.0.1:8000 PYTHONPATH=src .venv-ui/bin/python \
  -m streamlit run src/taxi_intelligence/dashboard/fare_app.py --server.port 8501 --server.address 127.0.0.1

# Terminal 3 — demand dashboard
TAXI_DEMAND_API_BASE_URL=http://127.0.0.1:8000 PYTHONPATH=src .venv-ui/bin/python \
  -m streamlit run src/taxi_intelligence/dashboard/demand_app.py --server.port 8502 --server.address 127.0.0.1
```

---

## The run (what to click → what to say)

### 1. Framing — 30s
> "NYC Taxi Intelligence: an end-to-end Spark system that forecasts next-hour pickup demand by zone and estimates trip fares — fully reproducible."

### 2. Architecture — 30s  *(deck's architecture slide)*
> "TLC data → Spark clean/validate → features → Spark MLlib models → MLflow → FastAPI → Streamlit, plus a Kafka replay that scores a fixed model like a live feed."

### 3. Data & processing — 1 min
> "We process NYC TLC Yellow Taxi — ~5.95M accepted trips across the months we ingested. Every source trip is preserved; invalid rows are quarantined with reasons. January alone: 2,964,624 raw → 2,952,588 accepted."

### 4. The API — 1.5 min  → open `127.0.0.1:8000/docs`
- Expand `GET /demand/forecast` → **Try it out** → pick a zone/hour → **Execute** → show the JSON.
- Expand `POST /fare/estimate` → **Try it out** → enter pickup + dropoff zone → **Execute** → show the fare.
> "Both predictions served behind one FastAPI service, loaded from tracked model artifacts."

### 5. Demand dashboard — 2 min  → open `127.0.0.1:8502`
- Pick a taxi zone + hour → show forecast vs actual → show the spread vs concentrated delay comparison.
> "The weekly baseline hits 2.98 MAE. The non-trivial insight: *where* recent history goes missing matters more than how much — concentrating missing trips in 10 zones raised error by 0.350, versus 0.052 when spread out."

### 6. Fare dashboard — 1.5 min  → open `127.0.0.1:8501`
- Enter pickup + dropoff zone → show the estimate.
> "A simple route-median baseline gets $2.99 MAE — nearly 2× better than linear regression at $6.08. Adding time-of-day improves it further on a later month."

### 7. Streaming / replay — 1.5 min  → run the Kafka replay (or show saved evidence)
> "Held-out trips replay through Kafka and Spark Structured Streaming, scoring a fixed model at simulated forecast times — no future information is exposed. We call it 'Historical replay — live processing.'"

*(If replay is flaky live: show the saved comparison table — the RUNBOOK allows this.)*

### 8. Reproducibility — 1 min  → MLflow UI (or just say it)
> "Every result is rebuildable and traced: MLflow experiment tracking, Docker images pinning Spark/Python/Java, 19 unit tests, and checksum-pinned artifacts."

### 9. Conclusion — 30s
> "An end-to-end, reproducible system for two prediction tasks. The takeaway: simple chronological baselines are strong, trained models improve on later windows, and the location of missing demand history matters most."

---

## If something breaks

| Problem | Fallback |
|---|---|
| A dashboard won't load | Show the `/docs` JSON response + the deck's results slide |
| Replay won't start | Show the **saved** replay comparison (pre-approved in the RUNBOOK) |
| API down | Walk the deck's results table — the numbers are the story |

**Golden rule:** the demo only needs to illustrate the value, not run every component. If one piece misbehaves, move on.

---

## Key numbers (for Q&A)

| Metric | Value |
|---|---|
| January trips: raw → accepted | 2,964,624 → 2,952,588 (12,036 quarantined) |
| Demand MAE — weekly baseline (served) vs linear | 2.980 vs 3.485 (Jan 25–31) |
| Demand MAE — GBT vs weekly (offline) | 3.434 vs 3.893 (Feb 22–29) |
| Delay experiment — spread vs concentrated | +0.052 vs +0.350 |
| Fare MAE — route median (served) vs linear | $2.99 vs $6.08 (Jan 25–31) |
| Fare MAE — route+time vs route median (offline) | $2.91 vs $3.06 (Feb 22–29) |

API routes: `GET /demand/forecast`, `POST /fare/estimate`.
