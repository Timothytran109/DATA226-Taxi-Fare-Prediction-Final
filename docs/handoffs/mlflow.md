# January evaluation MLflow import

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02.

## Identity and starting state

- **Status: done** — Imported the completed January 2024 demand and fare evaluations into a local MLflow experiment. Date: 2026-12-02.
- **Status: done** — Branch `tim/data-profiling`, base `d6ea399`. The worktree contains unrelated uncommitted changes from other workstreams; preserve them.
- **Status: done** — Read `AGENTS.md`, required project context, worklog format, and the demand baseline/model and fare baseline/model handoffs. The five cited JSON reports exist.
- **Status: done** — `mlruns/`, `mlartifacts/`, and `mlflow.db` were already ignored. Added `.venv-mlflow/` to `.gitignore`; MLflow will run in this isolated pinned environment.

## Plan and acceptance criteria

- **Status: done** — Added an isolated MLflow 3.18.0 input and hash-generated lock, a report-driven importer, and focused tests. No training, serving, Spark lock, or shared Docker configuration was changed.
- **Status: done** — Created four completed-evaluation runs: weekly demand, demand linear regression (including overall/affected simulated-delay and fallback metrics), route-median fare, and fare linear regression. Logged units in metric names; split bounds, scored counts, source batch IDs, documented features/parameters, and source report artifacts are included.
- **Status: done** — The importer audits unexpected top-level fields and missing required top-level/nested fields, refuses schema drift, reports absent date context, and fingerprints each exact report set for idempotent reruns.
- **Status: done** — Imported twice into the ignored SQLite store. The second import reused the same four run IDs; readback verified all metrics, parameters, tags, and attached report SHA-256 values.

## Source-report notes

- **Status: done** — Demand weekly baseline: `data/demand/baseline/yellow/year=2024/month=01/v1/batch=1bcc19788217afd23a681fad/report.json`.
- **Status: done** — Demand model training: `artifacts/demand-model/yellow/year=2024/month=01/v1/batch=faf2bdb5258f3dfa4a37418d/report.json`; scoring/delay comparison: `data/demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052/report.json`.
- **Status: done** — Fare route-median baseline: `data/demand/yellow/year=2024/month=01/v1/fare-baseline/report.json`; fare model comparison: `artifacts/fare-model/january-2024/report.json`.
- **Status: done** — Schema audit found no missing required fields and no unexpected top-level fields in the five reports. Missing split-date fields are explicitly reported: demand score `identity.test_window`; fare baseline and fare model `split_dates.train`, `split_dates.validation`, and `split_dates.test`. The importer uses handoff windows (demand model: train Jan 8–21 after Jan 1–7 warm-up, validation Jan 22–24, test Jan 25–31; fare: train Jan 1–21, validation Jan 22–24, test Jan 25–31).

## Implementation and early checks

- **Status: done** — Branch `tim/data-profiling`. Files changed for this task: `src/taxi_intelligence/experiments/__init__.py`, `src/taxi_intelligence/experiments/mlflow_import.py`, `tests/unit/test_mlflow_import.py`, `requirements.mlflow.in`, generated `requirements.mlflow.lock`, `.gitignore`, and this handoff. Unrelated worktree changes were preserved.
- **Status: done** — `PYTHONPATH=src .\.venv\Scripts\python.exe -m unittest discover -s tests\unit -p test_mlflow_import.py -v` passed 2 focused tests.
- **Status: done** — Ruff check and format check passed for the importer and focused test. `git diff --check` passed.
- **Status: done** — `.\.venv-mlflow\Scripts\python.exe -m pip check` reported no broken requirements; isolated MLflow version is 3.18.0.

## Reproduction commands

Run from the repository root in PowerShell.

**Status: done — isolated install**

```powershell
.\.venv\Scripts\python.exe -m venv .venv-mlflow
.\.venv-mlflow\Scripts\python.exe -m pip install --require-hashes -r requirements.mlflow.lock
```

The lock was generated with:

```powershell
.\.venv\Scripts\python.exe -m piptools compile --generate-hashes --output-file=requirements.mlflow.lock requirements.mlflow.in
```

**Status: done — import or safely rerun**

```powershell
$env:PYTHONPATH='src'
.\.venv-mlflow\Scripts\python.exe -m taxi_intelligence.experiments.mlflow_import
```

Uses `sqlite:///mlflow.db`; the database and `mlruns/` artifact directory are Git-ignored.

**Status: done — launch the local UI**

```powershell
.\.venv-mlflow\Scripts\mlflow.exe ui --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000 --workers 1
```

The UI smoke test returned HTTP 200 on `http://127.0.0.1:5000/`; the UI worker was stopped afterward and port 5000 was verified clear.

## Imported results

- **Status: done** — MLflow experiment `DATA 226 January 2024 evaluations` contains exactly four completed imported runs:

| Run | Run ID | Metrics | Parameters | Attached reports |
|---|---|---:|---:|---:|
| `weekly_demand` | `f43cc103b34b42589e531e8506527f5b` | 12 | 15 | 1 |
| `demand_linear_regression` | `bb704ebe94a54dc2ba0b22323fda7d67` | 79 | 24 | 3 |
| `route_median_fare` | `52c6a5243f0c402ab20e0f23f90d5b1a` | 17 | 16 | 1 |
| `fare_linear_regression` | `b0041b33f932404b8dca799bcd4a6f64` | 15 | 22 | 2 |

- **Status: done** — Key test metrics were read back: weekly demand MAE `2.9797437986601483` pickups/zone-hour on 44,184 rows; complete-history demand linear regression MAE `3.485118324967749` on 44,184 paired keys; route-median fare MAE `$2.988688137068779` on 691,246 trips; fare linear regression MAE `$6.084679000339409` on the same 691,246 trips. Demand simulated-delay and fallback MAEs are also logged for overall, affected, and each own-flag subset.
- **Status: done** — Metric key suffixes identify units (`_mae_pickups_per_zone_hour`, `_mae_usd`, `_mae_delta_*`, `_count`, and `_fraction`); split boundaries are `split.<name>.start_inclusive/end_exclusive` parameters. Source batch IDs, estimator settings, and documented features are logged as parameters.
- **Status: done** — Readback re-downloaded every attached report and matched its source SHA-256. Reports are stored under `mlruns/1/<run_id>/artifacts/source-reports/`; `mlflow.db`, `mlruns/`, and `.venv-mlflow/` are ignored.
- **Status: done** — A second identical import reused all four run IDs and the experiment still contained four imported runs. Direct `MlflowClient` readback confirmed run names, metric/parameter counts, and source-report artifact directories.

### Source report hashes and field audit

| Report | SHA-256 |
|---|---|
| Weekly demand baseline | `a065c16b31d9a49a3a653e0acdf6044e8b122a66e9a212d9dda73b410cffc4b6` |
| Demand linear regression | `539b132106604af4f4f9a9839113c254ed5fe7c7d57d1537a2790b160bb151b2` |
| Demand delay scores | `4be1dc23289c64e65f8b14bde1181080d64f1014e34bb81bb202846a3f24fcbd` |
| Route-median fare | `186d1b5c1d6c648a02238d97e8fc6652102a72557a4861288167c85f41ba42a0` |
| Fare linear regression | `3a95cbd423decc4b222415f87a4bdc4dc537fa08a1f73e989a6aeea73472848a` |

- **Status: done** — The audit found no missing required fields and no unexpected top-level fields. The scoring report lacks `identity.test_window`; the fare reports lack `split_dates.train`, `split_dates.validation`, and `split_dates.test`. Handoff dates were logged as parameters, with the demand model training window beginning Jan 8 after its Jan 1–7 warm-up.

## Blocker and next step

- **Status: done** — The initial file-store attempt was rejected because MLflow 3.18 marks the filesystem tracking backend as maintenance mode. The importer now defaults to SQLite (`sqlite:///mlflow.db`), and the completed import/readback/UI checks passed. No unresolved blocker remains.
- **Status: pending** — To reopen the experiment, run the UI command above. Future evaluations should be added only from reviewed source reports; this importer does not train models.
