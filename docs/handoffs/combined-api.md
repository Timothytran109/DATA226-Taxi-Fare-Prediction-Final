# Combined fare and demand API handoff

For current commands and serving defaults, see the [teammate demo](../RUNBOOK.md#one-demo-sequence). The dated notes below record the original work. Follow-up: published on `tim/data-profiling` on 2026-12-02.

Owner area: serving (Kaushik, with Tramy's fare route). Run on 2026-12-02 with Claude Code assisting. Status: **PASS** on the real artifacts. Changes are local and uncommitted.

This file also serves as the task worklog.

**Shared API base URL: `http://127.0.0.1:8000`**

| Route | Purpose |
|---|---|
| `POST /fare/estimate` | Route-median pre-trip fare estimate |
| `GET /demand/forecast` | Saved historical demand forecast (weekly baseline) with actual and simulated comparisons |

Generated docs are at `http://127.0.0.1:8000/docs`.

## Starting state

Branch `tim/data-profiling`, base `d6ea399`. The checkout holds uncommitted work from several agents and was preserved. Fare serving had `routes/fare.py`, a temporary `fare_app.py`, `requirements.api.in` and `requirements.api.lock` (host virtual environment). Demand serving had `routes/demand.py`, `demand_results.py`, `demand_app.py` and `requirements.demand-api.lock` (disposable pipeline container).

## Plan and acceptance

1. Add `serving/app.py` that reuses `load_fare_estimator`, `load_comparison` and both existing routers. Fail startup if either artifact is invalid. Leave route modules and standalone entry points in place.
2. Make `requirements.api.in` and `requirements.api.lock` the single serving setup: keep existing pins and add the pipeline's PyArrow pin. Remove the demand-only lock after the combined smoke tests pass. Leave `requirements.lock`, `pyproject.toml` and Docker files unchanged.
3. Verify in a fresh virtual environment: tests, both smoke tests on one base URL, and unchanged responses against the standalone apps.

## Changes

- New: [app.py](../../src/taxi_intelligence/serving/app.py), the combined app and launcher.
- New: [test_combined_api.py](../../tests/unit/test_combined_api.py), four tests.
- [requirements.api.in](../../requirements.api.in): added `pyarrow==19.0.1`, matching the pipeline pin.
- [requirements.api.lock](../../requirements.api.lock): recompiled with `pip-compile --generate-hashes`. Every earlier pin and hash is kept, PyArrow is the only added package, and it contains every hash from the removed demand lock.
- Removed `requirements.demand-api.lock`, and pointed the [demand handoff](demand-api.md#launch) at the shared lock.
- Route modules, loaders, standalone apps, the Spark lock, `pyproject.toml`, Docker files, model training and the dashboard were not changed.

## Install

PowerShell, from the repository root, with Python 3.12. Skip the first line if `.venv` already exists.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.api.lock
```

No Spark, Java or Docker is needed to serve. To change dependencies, edit `requirements.api.in` and recompile with pip-tools:

```powershell
.\.venv\Scripts\python.exe -m piptools compile --generate-hashes --output-file=requirements.api.lock requirements.api.in
```

## Launch

Run from the repository root, because the default artifact paths are relative to it.

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m taxi_intelligence.serving.app
```

It listens on `127.0.0.1:8000`; `--host` and `--port` override that. Stop it with Ctrl+C. The existing fare dashboard already defaults `TAXI_FARE_API_BASE_URL` to this URL.

| Local input (Git-ignored, except the contract) | Default path | Override |
|---|---|---|
| Fare route medians | `artifacts/fare-serving/january-2024/route-medians.json` | `TAXI_FARE_ARTIFACT_PATH` |
| TLC zone lookup | `data/reference/taxi_zones/taxi_zone_lookup.csv` | `TAXI_ZONE_LOOKUP_PATH` |
| Zone contract | `configs/contracts/yellow-january-v1.json` | `TAXI_ZONE_CONTRACT_PATH` |
| Demand comparison, with sibling `report.json` | `data/demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052/comparison` | `TAXI_DEMAND_COMPARISON_PATH` |

Both artifacts load once before the server starts. If either is missing or invalid, the launcher logs `Combined API startup failed: ...` and exits with status 1, so neither route is served. Use the standalone entry points below to run one side alone.

## Smoke test

With the server running, in a second PowerShell window:

```powershell
$base = 'http://127.0.0.1:8000'
(Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$base/fare/estimate" -ContentType 'application/json' -Body '{"pickup_zone_id":1,"dropoff_zone_id":1,"requested_pickup_datetime":"2024-01-25T12:30:00"}').Content
(Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$base/fare/estimate" -ContentType 'application/json' -Body '{"pickup_zone_id":1,"dropoff_zone_id":2,"requested_pickup_datetime":"2024-01-25T12:30:00"}').Content
(Invoke-WebRequest -UseBasicParsing -Uri "$base/demand/forecast?zone_id=161&target_hour=2024-01-25T19:00:00").Content
```

Observed, all HTTP 200 through the same base URL:

```json
{"estimated_fare_usd":105.0,"currency":"USD","estimator":"route_median","used_overall_median":false,"requested_time_affects_estimate":false}
{"estimated_fare_usd":12.8,"currency":"USD","estimator":"route_median","used_overall_median":true,"requested_time_affects_estimate":false}
{"zone_id":161,"issue_hour":"2024-01-25T19:00:00","target_hour":"2024-01-25T19:00:00","predicted_pickups":606,"forecast_method":"weekly_baseline","actual_pickups":533,"historical_comparison":{"label":"Historical replay comparison. Spread and concentrated delays and their incomplete-history flags are simulated.","scoring_batch":"batch=12e73454fb110b990a465052","complete_history":{"simulated":false,"previous_hour_pickups_seen":634,"model_prediction":632.9620310990128},"spread_delay":{"simulated":true,"incomplete_history_flag":true,"previous_hour_pickups_seen":579,"model_prediction":591.3218327726009,"fallback_prediction":606.0},"concentrated_delay":{"simulated":true,"incomplete_history_flag":true,"previous_hour_pickups_seen":455,"model_prediction":497.4421129094179,"fallback_prediction":606.0}}}
```

So route 1→1 is $105.00, unseen route 1→2 is $12.80 with fallback, and zone 161 at 19:00 on Jan 25 forecasts 606 pickups against a historical actual of 533. Request and error contracts are unchanged: see the [fare handoff](fare-serving.md#fastapi-and-streamlit-integration--2026-12-02) and [demand handoff](demand-api.md#request).

## Standalone entry points

Both remain available with the same environment and `PYTHONPATH`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn taxi_intelligence.serving.fare_app:app --host 127.0.0.1 --port 8002

$env:TAXI_DEMAND_COMPARISON_PATH = 'data/demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052/comparison'
.\.venv\Scripts\python.exe -m taxi_intelligence.serving.demand_app --port 8003
```

The standalone demand app defaults to the container path, so host runs need that variable. The combined app uses the same variable, so unset it or keep it pointing at this directory. The Docker demand launch in the demand handoff also still works with the shared lock.

## Checks run

- Windows, Python 3.12.10: a new virtual environment installed only from the shared lock passed `pip check` and the combined (4), demand (6), fare API (4) and fare client (2) tests. It has no PySpark.
- The documented install command also succeeded in the existing `.venv`, which ran the live smoke tests.
- Combined tests cover both routes in one app, identical OpenAPI operations and schemas to each standalone app, and startup failure for an invalid artifact on either side. They use invented fixtures.
- With the combined app and both standalone apps running on the real artifacts, 1,030 requests returned identical status codes and bytes: 791 fare 200, 229 demand 200, 1 demand 404, 5 fare and 3 demand 422, and 1 fare 405.
- The combined OpenAPI document lists only the two routes, and the existing fare client received $105.00 and $12.80 with the expected fallback flags from the shared URL.
- In the linux pipeline container, the shared lock installed with hash checking, `pip check` passed, the same 16 tests passed, and the standalone demand server answered the zone 161 request.
- Ruff check and format check passed on the two new Python files. All test servers were stopped.
- A Starlette deprecation warning about `TestClient` with HTTPX appears in tests. The full unit suite was not run.

## Limitations and next step

Local demo only: no authentication, CORS configuration or health route. Demand results cover Jan 25–31 2024 and are saved lookups, not live inference. The combined route contracts are still proposed in shared documents.

Next, in separate runs: connect the dashboard demand view to this base URL, then Kafka replay. Fare dashboard files were left unchanged. When shared documents are free to edit, record the launch in the runbook and the API contracts in `CONTRACTS.md`. The pending registration item in the fare handoff is complete with this change.
