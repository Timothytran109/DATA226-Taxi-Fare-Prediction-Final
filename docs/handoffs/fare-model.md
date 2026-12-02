# Tramy January 2024 fare model

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02.

## Starting state and scope

- **Status: done** — Branch `tim/data-profiling`, base commit `d6ea399` (`d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`).
- **Status: done** — Read `AGENTS.md` and required project context, plus the January fare-baseline handoff and `src/taxi_intelligence/models/fare_baseline.py`.
- **Status: done** — Existing worktree includes changes from other work, notably the demand baseline/test and February-ingestion manifest/worklog/test, along with the prior fare baseline, test, Streamlit scaffold, and other local work. Preserve them. Do not edit Streamlit, FastAPI, shared docs, Docker configuration, or the baseline module.
- **Status: done** — Reuse the accepted batch, geographic drop-off/finite-positive fare rules, Jan 1–21 / Jan 22–24 / Jan 25–31 splits, and route-median baseline. The prior baseline report cross-check is 691,246 test rows at USD 2.988688 MAE.

## Plan and acceptance criteria

- **Status: done** — Added one Spark MLlib regression pipeline using categorical pickup/drop-off zones and pickup-time day-of-week, hour, and day-of-month only. Historical pickup time is a proxy for requested time.
- **Status: done** — StringIndexer/OneHotEncoder and LinearRegression fit on training rows only. Unseen-zone handling preserves evaluation occurrences. The input projection excludes all post-trip fields and does not deduplicate.
- **Status: done** — Route-median and model estimates are scored side-by-side on the same eligible validation/test occurrences, with multiset and row-count checks. Recommendation uses validation MAE; test MAEs and signed difference are reported separately.
- **Status: done** — Added a focused Spark fixture test for training-only category fitting, unseen zones, duplicate rows, and paired scoring.

## Planned paths and execution

- **Status: done** — Branch `tim/data-profiling`. This task's changes are limited to `src/taxi_intelligence/models/fare_model.py`, `tests/unit/test_fare_model.py`, and `docs/handoffs/fare-model.md`; other worktree changes were preserved.
- **Status: done** — Used `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/accepted/` and its sibling `report.json`, plus `data/reference/taxi_zones/taxi_zone_lookup.csv` and its pinned receipt. The prior baseline report at `data/demand/yellow/year=2024/month=01/v1/fare-baseline/report.json` was available and matched.
- **Status: done** — Model and report were written to `artifacts/fare-model/january-2024/pipeline-model/` and `artifacts/fare-model/january-2024/report.json`. Both paths are ignored by Git; the compose service bind-mounts the host `artifacts/` and `data/` directories.
- **Status: done** — Reused the existing Docker pipeline image with read-only source/tests mounts and `PYTHONPATH=/app/task-src`; no shared image or dependency files were changed.
- **Status: done** — Exact full rerun command from repository root (focused fixture, then real Docker evaluation):

  ```powershell
  docker compose run --rm -T -v "./src:/app/task-src:ro" -v "./tests:/app/tests:ro" -e "PYTHONPATH=/app/task-src" pipeline sh -c "printf '%s\n' 'numpy==2.5.5 --hash=sha256:704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507' > /tmp/numpy-requirements.txt && python -m pip install --no-cache-dir --require-hashes -r /tmp/numpy-requirements.txt && python -m unittest discover -s /app/tests/unit -p test_fare_model.py -v && python -m taxi_intelligence.models.fare_model"
  ```

## Verification and handoff

- **Status: done** — The initial image lacked NumPy, required by PySpark MLlib. Installed the existing notebook-lock pin (NumPy 2.5.5, hash checked) only inside the disposable Docker run. The first fixture then exposed an omitted baseline-fallback field in the evaluation summary; added that field and reran successfully. No dependency or Docker configuration was changed.
- **Status: done** — `ruff check` passed for the module and test; `ruff format` left both unchanged; `ruff format --check` passed. Pylance syntax check reported no syntax errors. The exact Docker command above passed the focused test (`Ran 1 test in 21.530s`, `OK`) and completed the January evaluation.
- **Status: done** — Eligibility: 2,952,588 input rows; 19,506 non-geographic drop-offs; 38,098 non-finite/non-positive fares; 362 overlap; 57,242 excluded; 2,895,346 eligible. Splits: 1,920,031 train, 284,069 validation, 691,246 test.
- **Status: done** — Features: categorical pickup and drop-off zones plus pickup day-of-week, hour, and day-of-month. Historical pickup time is a proxy for requested time. StringIndexer, OneHotEncoder, and LinearRegression were fit using Jan 1–21 training rows only; unseen zones use `handleInvalid="keep"`. No distance, duration, payment, or other post-trip features were used. Route medians use training rows and approximate `percentile_approx` (accuracy 1000).
- **Status: done** — Validation MAE: route median USD 3.082967 (284,069 scored; 1,189 overall-median fallbacks), linear regression USD 6.034136 (284,069 scored). Recommend **route median** for serving, selected using validation MAE.
- **Status: done** — Test MAE: route median USD 2.988688137 (691,246 scored; 2,695 overall-median fallbacks), linear regression USD 6.084679000 (691,246 scored). Model-minus-baseline difference: **+USD 3.095991**. Both estimators scored the same trip occurrences; row-preservation checks passed.
- **Status: done** — The paired route-median result exactly matches the prior baseline report and task cross-check: 691,246 test rows at USD 2.988688 rounded to six decimals. No mismatch to explain.
- **Status: done** — Generated outputs remain under ignored `artifacts/fare-model/january-2024/`; no unresolved blocker remains.
- **Status: pending** — Next step: agree on the fare API contract and connect the working Streamlit form.
