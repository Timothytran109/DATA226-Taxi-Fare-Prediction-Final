# Historical demand forecast API handoff

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02.

Owner area: serving (Kaushik). Run on 2026-12-02 with Claude Code assisting. Status: **PASS** in Docker on the real artifact. Changes are local and uncommitted. The route and response shape are **proposed** until the Streamlit consumer reviews them; shared contracts were not edited.

This file also serves as the task worklog.

## Starting state

Branch `tim/data-profiling`, base `d6ea399`. The checkout holds uncommitted work from this and other agents, including fare serving. `serving/` and `serving/routes/` held only empty `__init__.py` files. No FastAPI app, route or dependency existed. The fare handoff lists its router and dependency choice as pending.

## Plan and acceptance

1. Add a demand router and a demand-only app entry in new files. Do not edit shared app registration, `pyproject.toml`, existing locks or Docker files.
2. Read the verified comparison Parquet once with PyArrow. Verify the sibling report, file inventory, physical schema, key uniqueness and values, and fail startup clearly otherwise.
3. Add a separate hash-pinned lock for FastAPI and Uvicorn, installed into a disposable container.
4. Test with fixtures, then smoke-test the running server against the real artifact.

## Files changed

All new:

- [demand_results.py](../../src/taxi_intelligence/serving/demand_results.py): artifact loading and checks, PyArrow only
- [routes/demand.py](../../src/taxi_intelligence/serving/routes/demand.py): `create_demand_router(results)` and response models
- [demand_app.py](../../src/taxi_intelligence/serving/demand_app.py): demand-only app and launcher
- [test_demand_api.py](../../tests/unit/test_demand_api.py): six tests
- The demand-only lock added in this task was later folded into [requirements.api.lock](../../requirements.api.lock) and removed; see the [combined API handoff](combined-api.md)
- This handoff

## Artifact

`data/demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052/comparison/` with sibling `report.json`, SHA-256 `4be1dc23289c64e65f8b14bde1181080d64f1014e34bb81bb202846a3f24fcbd`. It has 44,184 unique `(zone_id, target_hour)` rows: 263 geographic zones, Jan 25 00:00 through Jan 31 23:00.

The server loads it once at startup. `TAXI_DEMAND_COMPARISON_PATH` overrides the comparison directory (container default under `/app/data/...`). The report must sit beside that directory and match the checksum above, so a relocated copy works but a different or rescored batch is refused until the pin in `demand_results.py` is updated. Startup also checks the file inventory, physical schema (timezone-free microsecond `target_hour`), unique hour-aligned keys, non-null finite nonnegative values, no excluded rows, and the row count. Any failure logs one `Demand comparison artifact is missing or invalid` error and exits with status 1.

## Launch

The local demo now uses the [combined API](combined-api.md) on port 8000. The standalone demand launch below remains available.

PowerShell, from the repository root, with the pipeline image built. The container installs the API lock at each start, so it needs access to the package index. The image is not rebuilt.

```powershell
$serve = 'python -m pip install -q --no-cache-dir --user --require-hashes -r /app/requirements.api.lock && exec python -m taxi_intelligence.serving.demand_app --host 0.0.0.0 --port 8000'
docker compose run -d --rm --name taxi-demand-api -p 127.0.0.1:8001:8000 -v ./src:/app/task-src:ro -v ./requirements.api.lock:/app/requirements.api.lock:ro -e PYTHONPATH=/app/task-src pipeline sh -c $serve
```

The API is at `http://127.0.0.1:8001`, with generated docs at `/docs`. It is published on the host loopback only. Port 8001 leaves 8000 free. Use `docker logs taxi-demand-api` for errors and `docker stop taxi-demand-api` to stop it. Omit `-d` to run in the foreground.

## Request

`GET /demand/forecast?zone_id=<int>&target_hour=<YYYY-MM-DDTHH:00:00>`

`target_hour` is the start of the hour on the published source clock. Do not add `Z` or an offset, and do not convert time zones.

| Status | When |
|---|---|
| 200 | A saved result exists |
| 404 | Geographic zone and well-formed hour with no saved result, such as any hour outside Jan 25–31 2024. `detail` is a string |
| 422 | Missing or non-integer `zone_id`; an ID that is not a geographic zone in the results (such as 264); missing, offset-bearing, non-hour or impossible `target_hour`. `detail` is a list with `loc` and `msg` |

## Smoke test

With the server running:

```powershell
$base = 'http://127.0.0.1:8001/demand/forecast'
curl.exe -s --retry 60 --retry-delay 2 --retry-all-errors -w "`nHTTP %{http_code}`n" "$base`?zone_id=161&target_hour=2024-01-25T19:00:00"
curl.exe -s -w "`nHTTP %{http_code}`n" "$base`?zone_id=161&target_hour=2024-01-24T23:00:00"
curl.exe -s -w "`nHTTP %{http_code}`n" "$base`?zone_id=161&target_hour=2024-01-25T19:00:00Z"
```

Observed: 200 with weekly forecast **606** and actual **533**; 404 `{"detail":"No saved demand result for zone 161 at 2024-01-24T23:00:00"}`; 422 with `expected YYYY-MM-DDTHH:00:00 with no timezone offset`. `zone_id=abc` and `zone_id=264` also returned 422.

## Real response

Returned by the running server for Midtown Center, zone 161, reformatted with indentation only:

```json
{
  "zone_id": 161,
  "issue_hour": "2024-01-25T19:00:00",
  "target_hour": "2024-01-25T19:00:00",
  "predicted_pickups": 606,
  "forecast_method": "weekly_baseline",
  "actual_pickups": 533,
  "historical_comparison": {
    "label": "Historical replay comparison. Spread and concentrated delays and their incomplete-history flags are simulated.",
    "scoring_batch": "batch=12e73454fb110b990a465052",
    "complete_history": {
      "simulated": false,
      "previous_hour_pickups_seen": 634,
      "model_prediction": 632.9620310990128
    },
    "spread_delay": {
      "simulated": true,
      "incomplete_history_flag": true,
      "previous_hour_pickups_seen": 579,
      "model_prediction": 591.3218327726009,
      "fallback_prediction": 606.0
    },
    "concentrated_delay": {
      "simulated": true,
      "incomplete_history_flag": true,
      "previous_hour_pickups_seen": 455,
      "model_prediction": 497.4421129094179,
      "fallback_prediction": 606.0
    }
  }
}
```

## Wiring Streamlit

| Fields | Meaning | Suggested display |
|---|---|---|
| `predicted_pickups`, `forecast_method` | **Default forecast:** the weekly baseline, the same zone and hour one week earlier | Main forecast |
| `actual_pickups` | **Historical actual** for the target hour. Known only in hindsight | Separate "what happened" value, never as a forecast |
| `historical_comparison.complete_history.model_prediction` | Frozen model with complete history | Comparison only |
| `historical_comparison.spread_delay`, `.concentrated_delay` | **Simulated** delay scenarios: the previous-hour count seen, the model prediction, the flag and the fallback result | Comparison, labelled simulated |
| `*.fallback_prediction` | Weekly baseline if that scenario's `incomplete_history_flag` is true, otherwise its model prediction | With its scenario |
| `*.previous_hour_pickups_seen` | Previous-hour count given to the model in that scenario | Input context, not the target actual |
| `historical_comparison.label`, `.scoring_batch` | Disclosure text and source batch | Show the label near the comparison |

- Label the page **Historical replay — live processing** per the accepted decision, and note that this endpoint looks up saved results; it does not run a model or a stream.
- The weekly baseline is the default because it beat the model on the test week (MAE 2.9797 against 3.4851 with complete history). See the [model handoff](demand-model.md#results).
- In the example above, the delayed predictions are closer to the actual only because the model overpredicted. Do not present delay as improving accuracy.
- Model values are unrounded doubles. Round only for display.
- `issue_hour` equals `target_hour` by the scoring contract. The comparison Parquet has no issue-hour column, so the API derives it.

## For the fare work

Fare files and behavior were not touched in this task. Registration of both routers and the shared dependency lock were completed in the [combined API handoff](combined-api.md).

## Checks run

- Six tests passed in Docker with the API lock: missing artifact, missing report and launcher exit status; checksum and inventory changes; timezone-bearing schema, duplicate key, null value and non-hour key; weekly default, separate actual, issue hour and full-precision doubles; 404 cases; twelve malformed requests. They use invented fixture values and a real Uvicorn server. `pip check` reported no broken requirements. Without FastAPI the test module reports itself skipped.
- Against the running real server, all 44,184 saved keys were requested and compared with an independent PyArrow read of the comparison Parquet using exact equality, including every scenario double. `issue_hour` matched the sibling `predictions/` Parquet.
- First and last zone/hour examples returned 200, Feb 1 00:00 returned 404, `POST` returned 405, and the OpenAPI document listed only `/demand/forecast`.
- Starting with a nonexistent comparison path logged the clear error and exited 1.
- The scoring batch kept identical file sizes, modification times and SHA-256 values. The server used about 89 MiB after the sweep. The smoke-test container was stopped.
- Ruff 0.17.6 check and format check passed on the four new Python files; `git diff --check` passed. The full unit suite was not rerun.

## Limitations and next step

Historical results for Jan 25–31 2024 only. No authentication, CORS configuration, health route or live inference; this is a local demo service. A browser-side client would need CORS; server-side Streamlit requests do not. Next: the dashboard consumer reviews the response shape, then wires it with a configurable base URL such as `http://127.0.0.1:8001`. After review, update the shared contract, runbook and status. Streamlit, fare behavior, training, Kafka replay and Docker configuration were left alone.
