# Tramy January 2024 fare baseline

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02.

## Starting state and scope

- **Status: done** — Branch `tim/data-profiling`, starting commit `d6ea399` (`d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`).
- **Status: done** — Existing worktree has unrelated local changes and untracked files, including the Streamlit scaffold and `docs/worklogs/january-demand-delay-simulation.md`. Preserve all; do not edit the shared demand handoff, Docker configuration, or Streamlit app.
- **Status: done** — Required instructions and handoffs were read, along with Runbook sections for January processing and the Docker pipeline. The selected accepted batch exists at `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/accepted/`; its sibling report records 2,964,624 input rows, 2,952,588 accepted, 12,036 quarantined, and passing count/preservation checks. The pinned lookup and receipt exist and report SHA-256 `1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed` (263 geographic zones).

## Plan and acceptance criteria

- **Status: done** — Added a fare-baseline module that validates the selected batch/report and pinned lookup, applies only the pilot's geographic-drop-off and finite-positive-fare eligibility rules, and reports each exclusion plus overlap.
- **Status: done** — Uses the recorded January pickup clock; splits eligible rows into Jan 1–21 train, Jan 22–24 validation, and Jan 25–31 test. Route and overall approximate medians are fit on training only; unseen routes use the overall training median.
- **Status: done** — Evaluation checks route-median joins preserve row counts and reports USD MAE, scored rows, and fallback rows/rates for validation and test.
- **Status: done** — Ran the real baseline inside the existing Docker pipeline image. Source data remains read-only.

## Planned paths and commands

- **Status: done** — Source changes: `src/taxi_intelligence/models/fare_baseline.py`, `tests/unit/test_fare_baseline.py`, and this handoff only.
- **Status: done** — Input report: `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/report.json`; input Parquet: its sibling `accepted/`; pinned lookup: `data/reference/taxi_zones/taxi_zone_lookup.csv` and receipt.
- **Status: done** — Generated summary (ignored under `data/`): `data/demand/yellow/year=2024/month=01/v1/fare-baseline/report.json`.
- **Status: done** — Exact rerun from repository root:

  ```powershell
  docker compose build pipeline
  docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p test_fare_baseline.py -v
  docker compose run --rm -T pipeline python -m taxi_intelligence.models.fare_baseline
  ```

## Milestones, verification, and handoff

- **Status: done** — Targeted `ruff check` and `ruff format --check` passed for the module and test. Docker image build passed. `docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p test_fare_baseline.py -v` passed (1 test).
- **Status: done** — Docker baseline used the pinned accepted batch and zone receipt. Of 2,952,588 accepted rows, 19,506 failed geographic drop-off, 38,098 failed finite-positive fare, and 362 failed both. The union excluded 57,242; 2,895,346 rows remained eligible. No accepted pickup was outside January.
- **Status: done** — Split counts: train 1,920,031; validation 284,069; test 691,246. Approximate Spark `percentile_approx` medians used accuracy 1,000 and training only; 22,469 route medians were fit, and the overall training median was USD 12.80.
- **Status: done** — Validation: MAE USD 3.082967, 284,069 scored rows, route fallback 1,189 (0.4186%). Test: MAE USD 2.988688, 691,246 scored rows, route fallback 2,695 (0.3899%). Both route-median joins preserved evaluation row counts.
- **Status: done** — `git check-ignore -v` confirmed the generated report is ignored by `/data/*`; no source data was changed. No blockers observed.
- **Status: done** — Per Tim's separate confirmation, the Streamlit fixture works; it was not re-tested as part of this baseline task.
- **Status: pending** — Tramy's next step: evaluate one fare model on the same eligible rows and split, then connect the approved fare API.
