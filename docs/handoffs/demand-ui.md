# Standalone demand view handoff

For current commands and serving defaults, see the [teammate demo](../RUNBOOK.md#one-demo-sequence). The dated notes below record the original work. Follow-up: published on `tim/data-profiling` on 2026-12-02.

## Identity and starting state

- **Status: done** — Task: add a standalone Streamlit view for the saved historical demand API. Owner area: Tramy (dashboard). Date: 2026-12-02.
- **Status: done** — Branch `tim/data-profiling`, base commit `d6ea399`. The worktree contains unrelated uncommitted changes from other workstreams; preserve them.
- **Status: done** — Read `AGENTS.md`, required project context, and `docs/handoffs/demand-api.md`. Inspected the existing fare page (read-only), standalone demand route/app, and demand API tests.
- **Status: unverified** — The standalone API was unreachable both before and after implementation: the request to `http://127.0.0.1:8001/demand/forecast?zone_id=161&target_hour=2024-01-25T19%3A00%3A00` failed with “Unable to connect to the remote server.” No live API check is claimed. Streamlit was absent from the project/system Python environments.

## Plan and acceptance criteria

- **Status: done** — Changed only `src/taxi_intelligence/dashboard/demand_app.py`, `tests/unit/test_demand_ui.py`, and this handoff. Left the fare page, Docker configuration, shared API app, and dependency files unchanged.
- **Status: done** — Added zone/date/time selectors defaulting to zone 161 and source-clock hour `2024-01-25T19:00:00` with no timezone suffix. The app calls `GET /demand/forecast` using `TAXI_DEMAND_API_BASE_URL` (default `http://127.0.0.1:8001`).
- **Status: done** — Weekly forecast and historical actual display separately. The comparison table includes complete-history model output, simulated spread/concentrated delays, previous-hour counts, weekly fallback values, and whether fallback applies. API/network errors are displayed; no app fixture fallback exists.
- **Status: done** — Used the real response example from `demand-api.md` as a fixture. The app request and display path were smoke-tested against a local fixture HTTP server; the actual standalone API result remains unverified because port 8001 was unavailable.

## Launch and combined API

- **Status: done** — From the repository root, with Streamlit installed in the selected Python environment and the demand API running:

  ```powershell
  $env:PYTHONPATH = 'src'
  $env:TAXI_DEMAND_API_BASE_URL = 'http://127.0.0.1:8001'
  python -m streamlit run src\taxi_intelligence\dashboard\demand_app.py
  ```

- **Status: done** — API startup and artifact prerequisites remain as documented in [demand-api.md](demand-api.md#launch); this task did not change shared app registration or dependencies.
- **Status: done** — To use the future combined API, set `TAXI_DEMAND_API_BASE_URL` to its root URL (for example `http://127.0.0.1:8000`) before launching Streamlit. The page continues to append `/demand/forecast`.

## Verification

- **Status: done** — `$env:PYTHONPATH = 'src'; .\.venv\Scripts\python.exe -m unittest discover -s tests\unit -p 'test_demand_ui.py' -v` — **3 tests passed**. They verify the exact default query (no timezone suffix), the real handoff fixture’s 606 forecast / 533 actual and comparison rows, explicit 404/unreachable errors, and rejection of an invalid response.
- **Status: done** — Ruff check and format check passed for the new app and test. Pylance syntax checks reported no errors; diagnostics were empty for the test. The app has only `reportMissingImports` for Streamlit in the selected project interpreter, which does not include Streamlit.
- **Status: done** — Streamlit 1.68.0 `AppTest`, run from a temporary environment and against a local HTTP server serving the handoff fixture, confirmed defaults `(161, 2024-01-25, 19:00)` and separately displayed **606 weekly forecast pickups** and **533 historical actual pickups**. The comparison table rendered and no Streamlit errors appeared. The temporary environment was removed after testing.
- **Status: pending** — Once the standalone API is available, repeat the live request and verify its default result is 606 forecast pickups and 533 historical actual pickups. The fixture smoke test is not evidence that the API is running.
- **Status: done** — No blocker remains for the standalone UI implementation. Claude owns shared FastAPI registration and dependencies; neither was changed here.
