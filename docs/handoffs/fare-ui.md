# Tramy fare UI handoff

For current commands and serving defaults, see the [teammate demo](../RUNBOOK.md#one-demo-sequence). The dated notes below record the original work. Follow-up: published on `tim/data-profiling` on 2026-12-02.

## Starting state and scope

- **Status: done** — Task scope is one standalone Streamlit fare-estimator page and this handoff only. No model training, API endpoint, or demand chart is included.
- **Status: done** — Branch `tim/data-profiling`, starting commit `d6ea399` (full hash `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`). The worktree already contained unrelated changes in ingestion, validation, notebook, configuration, and shared documentation; preserve them.
- **Status: done** — Files checked before code edits: `AGENTS.md`, `README.md`, `docs/PROJECT.md`, `docs/AI_PLAYBOOK.md`, `docs/ARCHITECTURE.md`, `docs/CONTRACTS.md`, `docs/DECISIONS.md`, `docs/STATUS.md`, `docs/worklogs/README.md`, `docs/handoffs/demand-and-serving.md`, `docs/RUNBOOK.md`, `pyproject.toml`, `requirements.lock`, `compose.yaml`, and `src/taxi_intelligence/dashboard/__init__.py`.

## Plan and acceptance criteria

- **Status: done** — Added a standalone page under `src/taxi_intelligence/dashboard/` with pickup zone ID, drop-off zone ID, and requested pickup date/time.
- **Status: done** — Submit displays a fixed USD example labeled exactly **“Demo fixture — no model connected.”** Its response is behind one replaceable function.
- **Status: done** — Reused existing dependencies; no fare modeling, FastAPI, or demand chart added.
- **Status: unverified** — An interactive Streamlit run was not possible because Streamlit is absent from both checked Python environments.

## Changes and verification

- **Status: done** — Files changed for this task: `src/taxi_intelligence/dashboard/fare_app.py` and `docs/handoffs/fare-ui.md`.
- **Status: done** — From the repository root, launch with `python -m streamlit run src\taxi_intelligence\dashboard\fare_app.py`.
- **Status: unverified** — UI smoke steps: launch the command, enter pickup/drop-off zone IDs and requested date/time, submit, and confirm the labeled USD example appears. No interactive result was observed.
- **Status: done** — Pylance Python syntax check, targeted Ruff lint/format checks, and source assertions for all four inputs, exact label, USD fixture, and single response function passed.
- **Status: done** — Environment check observed `No module named streamlit` from both `.venv\Scripts\python.exe -m streamlit --version` and `python -m streamlit --version`; Streamlit is not in the existing runtime lock. No dependency was installed or added.
- **Status: done** — The fixture is in `src/taxi_intelligence/dashboard/fare_app.py`, function `_demo_fare_response`; replace this function with the agreed real API call.

## Decisions, blockers, and next steps

- **Status: done** — The existing handoff describes fare inputs and pre-trip metered fare in USD, but the fare target/features and serving contract remain unresolved in `docs/CONTRACTS.md`; the scaffold is explicitly a demo, not a model or API integration.
- **Status: pending** — Tramy's next unfinished step: run the January fare baseline, finalize the fare API contract, then connect the form to it.
- **Status: pending** — Add the demand chart only after Kaushik confirms the response fields.
