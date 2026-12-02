# January route-median fare export

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02.

## Identity and starting state

- **Status: done** — Task: export the verified January route-median fare estimator for later serving. Owner: Tramy (fare component). Date: 2026-12-02.
- **Status: done** — Branch `tim/data-profiling`, starting commit `d6ea399` (`d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`).
- **Status: done** — Read `AGENTS.md`, required project context, `docs/handoffs/fare-baseline.md`, `docs/handoffs/fare-model.md`, the fare baseline module/test, README, and Docker runbook. The worktree contains unrelated uncommitted and untracked changes; preserve them.
- **Status: done** — Confirmed the pinned accepted batch, sibling report, lookup, correct lookup receipt (`taxi_zone_lookup.csv.receipt.json`), and prior baseline report are present. Baseline report records 2,952,588 accepted rows, 1,920,031 training rows, 22,469 route medians, approximate median accuracy 1,000, and USD 12.80 overall training median.

## Plan and acceptance criteria

- **Status: done** — Added an exporter that calls the existing fare-baseline input loader and shared eligibility/median helpers. Extracted those helpers from the verified baseline implementation so evaluation and export use the same geographic-drop-off/finite-positive-fare rules, Jan 1–21 training split, and `percentile_approx` accuracy 1,000.
- **Status: done** — Exported nested pickup-zone/drop-off-zone median fares in USD, the overall training median, source batch identity, and inclusive/exclusive training dates to ignored `artifacts/fare-serving/january-2024/route-medians.json`.
- **Status: done** — Read the JSON artifact back and verified that known route 1→1 matches the Spark baseline calculation and absent geographic route 1→2 falls back to the overall training median. Added a focused fixture test for artifact lookup/fallback.
- **Status: done** — Ran the baseline regression fixture, export fixture, and full-data export in the existing Docker pipeline image using read-only source/tests mounts; generated outputs remain outside Git.

## Planned paths and execution

- **Status: done** — Task files: `src/taxi_intelligence/models/fare_baseline.py` (shared eligibility and median helper extraction), `src/taxi_intelligence/models/fare_serving.py`, `tests/unit/test_fare_serving.py`, and this handoff. No FastAPI, Streamlit, baseline handoff, or Docker configuration changes.
- **Status: done** — Input: `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/accepted/`, sibling `report.json`, and pinned `data/reference/taxi_zones/taxi_zone_lookup.csv` plus `taxi_zone_lookup.csv.receipt.json`.
- **Status: done** — Output: ignored `artifacts/fare-serving/january-2024/route-medians.json` (426,317 bytes on this run).
- **Status: done** — Exact Docker command from repository root:

  ```powershell
  docker compose run --rm -T -v "./src:/app/task-src:ro" -v "./tests:/app/tests:ro" -e "PYTHONPATH=/app/task-src" pipeline sh -c "python -m unittest discover -s /app/tests/unit -p test_fare_baseline.py -v && python -m unittest discover -s /app/tests/unit -p test_fare_serving.py -v && python -m taxi_intelligence.models.fare_serving"
  ```

## Milestones, verification, and handoff

- **Status: done** — Ruff check and format checks passed for the baseline/export modules and related tests. Pylance syntax checks reported no errors. In Docker, the fare-baseline fixture passed (1 test, 11.891s) and fare-serving fixture passed (1 test); the exact command above completed the full export.
- **Status: done** — Export used batch `processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741`, 2,952,588 accepted rows, and 1,920,031 eligible Jan 1–21 training rows. The route table has 22,469 pairs; median method is approximate Spark `percentile_approx`, accuracy 1,000. Overall training median: **USD 12.80**.
- **Status: done** — JSON readback verified route 1→1 at **USD 105.00**, matching the baseline Spark route calculation. Geographic route 1→2 is absent and resolves to **USD 12.80**, the overall training median. Readback also matched baseline route count, training count, median, dates, and source metadata.
- **Status: done** — `git check-ignore -v artifacts\fare-serving\january-2024\route-medians.json` confirmed `/artifacts/*` ignores the generated JSON. The export only reads source data; no source files were changed. No blockers remain.
- **Status: pending** — Next step: agree on the fare API request/response and error contract, then load this artifact in the fare serving path and connect the Streamlit form. FastAPI and Streamlit remain untouched in this task.

## FastAPI and Streamlit integration — 2026-12-02

### Starting state and scope

- **Status: done** — Read `AGENTS.md`, this handoff, `docs/handoffs/fare-ui.md`, the team demand/serving handoff, and relevant API contract context. Branch remains `tim/data-profiling`; preserve the unrelated dirty worktree.
- **Status: done** — Inspected `src/taxi_intelligence/serving/` and `serving/routes/`: each contains only an empty `__init__.py`; no FastAPI app or route exists to extend. `pyproject.toml` and `requirements.lock` do not include FastAPI/Uvicorn. The local virtual environment has neither FastAPI nor Streamlit.
- **Status: done** — User authorized an isolated fare router/app and API-only dependency lock; keep the Spark runtime lock, pipeline Docker image/configuration, and shared app entry point unchanged. No shared app exists, so use a temporary fare FastAPI app; Claude owns future registration alongside the demand router.
- **Status: pending** — Add `serving/routes/fare.py` with router import path `taxi_intelligence.serving.routes.fare:router` and temporary app `taxi_intelligence.serving.fare_app:app`. Load the configured artifact and geographic TLC lookup at startup without Spark.
- **Status: pending** — Replace the Streamlit demo fixture with an HTTP request to configurable `TAXI_FARE_API_BASE_URL`, display API estimate/fallback, and surface request errors.
- **Status: done** — Added isolated `requirements.api.in` and hash-checked `requirements.api.lock` for FastAPI, Uvicorn, and API test support. Left `pyproject.toml`, `requirements.lock`, Docker configuration, and shared app assembly unchanged.
- **Status: done** — Added `src/taxi_intelligence/serving/routes/fare.py` with the modular router and startup loader, plus `src/taxi_intelligence/serving/fare_app.py` as the temporary standalone app for testing. The future shared app can include `taxi_intelligence.serving.routes.fare:router` alongside the demand router.
- **Status: done** — The loader reads `artifacts/fare-serving/january-2024/route-medians.json`, validates artifact metadata and the pinned TLC lookup hash, and loads geographic zone IDs via the existing non-Spark `read_lookup` helper. A missing or malformed artifact fails application startup with a path-specific error. Request handling uses only the loaded in-memory route medians.
- **Status: done** — `POST /fare/estimate` accepts `pickup_zone_id`, `dropoff_zone_id`, and ISO `requested_pickup_datetime`; rejects either non-geographic/unknown zone with HTTP 422; and returns `estimated_fare_usd`, `currency`, `estimator`, `used_overall_median`, and `requested_time_affects_estimate`. Requested time is accepted but does not affect the route-median result.
- **Status: done** — Replaced the Streamlit demo fixture with `src/taxi_intelligence/dashboard/fare_client.py` calls to configurable `TAXI_FARE_API_BASE_URL` (default `http://127.0.0.1:8000`). The form displays the API estimate and fallback status; network, HTTP, and invalid-response errors are surfaced without a fixture fallback.
- **Status: done** — Focused tests are in `tests/unit/test_fare_api.py` and `tests/unit/test_fare_client.py`. No generated model/data artifacts were added to Git; the route-median JSON remains under ignored `artifacts/`.

### Launch and configuration

- **Status: done** — Branch: `tim/data-profiling`. Task files changed: `requirements.api.in`, `requirements.api.lock`, `src/taxi_intelligence/serving/routes/fare.py`, `src/taxi_intelligence/serving/fare_app.py`, `src/taxi_intelligence/dashboard/fare_client.py`, `src/taxi_intelligence/dashboard/fare_app.py`, `tests/unit/test_fare_api.py`, `tests/unit/test_fare_client.py`, and this handoff. The worktree also contains unrelated changes from other workstreams; they were preserved.
- **Status: done** — Input artifact: `artifacts/fare-serving/january-2024/route-medians.json`. Default lookup and contract: `data/reference/taxi_zones/taxi_zone_lookup.csv` and `configs/contracts/yellow-january-v1.json`. The API supports `TAXI_FARE_ARTIFACT_PATH`, `TAXI_ZONE_LOOKUP_PATH`, and `TAXI_ZONE_CONTRACT_PATH` overrides.
- **Status: done** — Install API dependencies from the repository root:

  ```powershell
  .\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.api.lock
  ```

- **Status: done** — Launch the standalone API from the repository root (actual command used for the live smoke test):

  ```powershell
  $env:PYTHONPATH = 'src'
  .\.venv\Scripts\python.exe -m uvicorn taxi_intelligence.serving.fare_app:app --host 127.0.0.1 --port 8000
  ```

- **Status: done** — Launch the existing Streamlit page in a separate Streamlit-enabled environment:

  ```powershell
  $env:PYTHONPATH = 'src'
  $env:TAXI_FARE_API_BASE_URL = 'http://127.0.0.1:8000'
  python -m streamlit run src\taxi_intelligence\dashboard\fare_app.py
  ```

  The local project environment did not contain Streamlit. For the smoke test only, Streamlit 1.68.0 was installed in a temporary environment outside the repository; no Streamlit dependency was added to the API lock.

### Verification and observed results

- **Status: done** — Focused API command: `$env:PYTHONPATH = 'src'; .\.venv\Scripts\python.exe -m unittest discover -s tests\unit -p 'test_fare_api.py' -v` — **4 tests passed**, covering known-route response, unseen-route fallback, geographic zone rejection, and startup failure on missing/invalid artifacts.
- **Status: done** — Focused client command: `$env:PYTHONPATH = 'src'; .\.venv\Scripts\python.exe -m unittest discover -s tests\unit -p 'test_fare_client.py' -v` — **2 tests passed**, covering the request payload/API result and explicit HTTP/network errors.
- **Status: done** — Ruff check and format check passed for the six fare source/test files. Pylance syntax checks reported no errors; diagnostics were empty for the API router, standalone API app, and client. The existing Streamlit page showed only `reportMissingImports` for `streamlit` in the selected project interpreter, which does not include Streamlit; the temporary Streamlit environment successfully ran the AppTest smoke test.
- **Status: done** — Live Uvicorn API smoke test loaded the exported artifact and lookup. `POST /fare/estimate` for route 1→1 returned HTTP 200 and USD 105.00 with `used_overall_median=false`; route 1→2 returned HTTP 200 and USD 12.80 with `used_overall_median=true`; unknown zone 999 returned HTTP 422. The API process was stopped after testing.
- **Status: done** — Streamlit `AppTest` submitted the existing form with pickup/drop-off zone 1→1 against the live API. It displayed `Estimated metered fare: $105.00 USD`, with no Streamlit error. The form submission ran in-process through AppTest rather than a browser; the `streamlit run` command above is the manual launch command.
- **Status: done** — No blocker remains for the isolated fare integration. A deprecation warning appeared from the installed Starlette `TestClient` / HTTPX combination, but the focused API tests and live endpoint smoke test passed.
- **Status: pending** — Claude to register `taxi_intelligence.serving.routes.fare:router` with the shared app alongside the demand router when shared app assembly is ready; then verify the combined service. Do not copy the temporary `fare_app.py` entry point into the shared app.
