# Final results: 14-month full-span run

This is the authoritative record of the final models' results. Every figure below is copied from `artifacts/fullspan-2023/report.json` or comes from a check that was actually run on 2026-12-03; the [task worklog](worklogs/final-results-docs.md) records how. "NOT AVAILABLE" marks facts that could not be established. Earlier January/February 2024 results are history; see [Start Here](START_HERE.md).

**Run identity.** `report.json`: `report_version` 1, `created_utc` `2026-12-03T19:00:10Z`, SHA-256 `6bce3d51024ae1fd6cc991e0e47d644b9851a4cf10778f8b9a6f1860e31c859c`, runtime 380.4 s, PySpark 3.5.6, master `local[2]`, driver memory `3g`. Produced by [`fullspan_train.py`](../src/taxi_intelligence/models/fullspan_train.py), committed in PR #6. The run executed in Claude's cloud workspace (Linux, outside Docker), and the artifact folder was copied to Kaushik's machine. Both copies were compared on 2026-12-03: 93 files, 6,212,215 bytes, and the same `report.json` SHA-256 in each.

## 1. Dataset

NYC TLC Yellow Taxi trip records, monthly Parquet, **14 months: 2023-01 through 2024-02** (`month_count` 14).

| Measure | Value |
|---|---:|
| Raw rows | 44,282,376 |
| Accepted rows | 43,871,310 |
| Quarantined rows | 411,066 (0.928% of raw) |
| `PICKUP_ZONE_NON_GEOGRAPHIC` | 410,303 |
| `PICKUP_OUTSIDE_MONTH` | 763 |
| `on_disk_bytes` (14 Parquet files) | 736,054,543 bytes = 0.74 GB |
| `uncompressed_bytes` | 6,371,884,792 bytes = **6.37 GB** (5.93 GiB) |

`uncompressed_bytes` is the sum of `pyarrow` `Table.nbytes`, the **decoded in-memory size**, over the 14 files. GB means 10^9 bytes. No other rejection reason occurred: a Spark recount of the cleaned output found only these two reasons in every month.

**Size measures differ; quote the one you mean.** A check run on 2026-12-03 read the Parquet footers of the same 14 files:

| Measure | Bytes | GB |
|---|---:|---:|
| Compressed column chunks (footer) | 735,930,100 | 0.74 |
| Uncompressed (Parquet-encoded) column chunks (footer) | 1,192,909,039 | 1.19 |
| Decoded in-memory, Arrow `Table.nbytes` (`report.json`) | 6,371,884,792 | 6.37 |

The earlier [Start Here](START_HERE.md#size-and-remaining-work) size of 158,338,390 bytes for January and February 2024 uses the footer measure; this check reproduced it exactly (78,840,292 + 79,498,098). The "6.4 GB" headline is the decoded in-memory size.

| Month | Raw rows | Accepted | Quarantined | Non-geographic pickup | Pickup outside month |
|---|---:|---:|---:|---:|---:|
| 2023-01 | 3,066,766 | 3,024,957 | 41,809 | 41,761 | 48 |
| 2023-02 | 2,913,955 | 2,876,346 | 37,609 | 37,554 | 55 |
| 2023-03 | 3,403,766 | 3,369,121 | 34,645 | 34,456 | 189 |
| 2023-04 | 3,288,250 | 3,252,010 | 36,240 | 36,145 | 95 |
| 2023-05 | 3,513,649 | 3,475,106 | 38,543 | 38,493 | 50 |
| 2023-06 | 3,307,234 | 3,271,849 | 35,385 | 35,344 | 41 |
| 2023-07 | 2,907,108 | 2,875,938 | 31,170 | 31,111 | 59 |
| 2023-08 | 2,824,209 | 2,795,837 | 28,372 | 28,338 | 34 |
| 2023-09 | 2,846,722 | 2,817,661 | 29,061 | 29,029 | 32 |
| 2023-10 | 3,522,285 | 3,490,356 | 31,929 | 31,876 | 53 |
| 2023-11 | 3,339,715 | 3,312,330 | 27,385 | 27,354 | 31 |
| 2023-12 | 3,376,567 | 3,360,793 | 15,774 | 15,731 | 43 |
| 2024-01 | 2,964,624 | 2,952,588 | 12,036 | 12,018 | 18 |
| 2024-02 | 3,007,526 | 2,996,418 | 11,108 | 11,093 | 15 |

Raw, accepted and quarantined counts come from `report.json`. The two reason columns come from the Spark recount, and every month's recount matched `report.json`.

## 2. Split

| Split | Window (start inclusive, end exclusive) |
|---|---|
| Train | 2023-01-01 to 2024-01-01 (all of 2023) |
| Validation | 2024-01-01 to 2024-02-01 (January 2024) |
| Test | 2024-02-01 to 2024-03-01 (February 2024) |

- Fare `train_rows`: **37,292,788** trips. Eligibility: accepted pickup, geographic drop-off zone, finite fare > 0.
- Demand `train_rows`: **2,259,696** zone-hours over **263** geographic zones. The first demand training hour is 2023-01-08 00:00, not 2023-01-01: rows need a non-null `lag_168h`, so the first week of 2023 only provides history (263 × (8,760 − 168) = 2,259,696).

## 3. Fare results

Target: `fare_amount` in USD per trip. Overall 2023 training median: $13.50.

| Model | Validation MAE | Validation RMSE | Test MAE | Test RMSE |
|---|---:|---:|---:|---:|
| Route median (2023), **served** | **2.922** | 6.526 | **2.952** | 8.652 |
| Linear regression | 6.372 | 9.822 | 6.333 | 11.266 |

Rows evaluated: validation 2,895,346; test 2,937,684. Linear regression features: one-hot pickup and drop-off zone, plus pickup day of week, hour and day of month (`maxIter` 30, `regParam` 0.1, `elasticNetParam` 0.0, standardization on).

## 4. Demand results

Target: pickups in one zone in the next hour.

| Model | Validation MAE | Validation RMSE | Test MAE | Test RMSE |
|---|---:|---:|---:|---:|
| Weekly baseline (`lag_168h`) | 4.177 | 15.823 | 3.680 | 12.914 |
| Previous-hour baseline (`lag_1h`) | 4.137 | 14.187 | 4.494 | 15.291 |
| Linear regression, **served** | **3.413** | 10.967 | **3.499** | 10.991 |
| Gradient-boosted trees (GBT) | 3.548 | 13.838 | 3.768 | 14.696 |

Rows evaluated: validation 195,672 (263 zones × 744 hours); test 183,048 (263 × 696). Linear regression: `lag_1h`, `lag_24h`, `lag_168h`, `zone_hour_mean`, one-hot hour of day and day of week (`maxIter` 50, `regParam` 0.01, `elasticNetParam` 0.0). GBT: the same six features as raw columns (`maxIter` 40, `maxDepth` 6, `stepSize` 0.1, `seed` 42).

GBT feature importances: `lag_1h` 0.754, `lag_168h` 0.113, `hour_of_day` 0.047, `lag_24h` 0.039, `day_of_week` 0.030, `zone_hour_mean` 0.017.

## 5. Model selection check

| Task | Lowest validation MAE | Lowest test MAE | Served model (code) |
|---|---|---|---|
| Demand | Linear regression (3.413) | Linear regression (3.499) | `SERVED_DEMAND_MODEL = "linear_regression_pred"` in [`serving/fullspan_app.py`](../src/taxi_intelligence/serving/fullspan_app.py) |
| Fare | Route median (2.922) | Route median (2.952) | 2023 route medians from `fare/route-medians.json` |

- Validation and test pick the **same winner** for both tasks. The baselines change order: on validation, previous-hour (4.137) beats weekly (4.177) and GBT beats both; on test, weekly (3.680) beats GBT (3.768) and previous-hour (4.494).
- **How the served models were chosen:** the serving code was written after `report.json` already contained both validation and test results, so the choice was not made blind to the test month. Choosing by validation MAE alone gives the same models, so the test figures above are not inflated by the choice.

## 6. GBT sanity check

**Yes, GBT is worse overall on test.** Its test MAE (3.768) is 0.268 above linear regression (+7.67%) and 0.088 above the weekly baseline. On validation it beats both baselines but not linear regression.

Bug checks (none found):
- **Feature order:** the saved GBT pipeline's `VectorAssembler` inputs are exactly `DEMAND_FEATURES` (`lag_1h, lag_24h, lag_168h, hour_of_day, day_of_week, zone_hour_mean`). The importances are keyed with the same list.
- **Leakage:** GBT trains on the same 2023-only rows as linear regression (see §8).
- **Parameters:** 40 trees, depth 6, step size 0.1, first-tree weight 1.0 and later trees 0.1, as configured. `maxBins` is Spark's default of 32 because the code does not set it.

What explains the gap: GBT is weak in the busiest zones.
- With `maxBins` 32, the saved trees use 30 distinct split points on `lag_1h`, and the highest is 166.5 pickups. In the 2023 training rows, `lag_1h` has a median of 0, a 90th percentile of 48, a 99th of 262, a 99.9th of 451 and a maximum of 1,106. So the trees cannot tell 200 recent pickups from 800. The other lag features top out similarly (`lag_24h` 167.5, `lag_168h` 161.5).
- Test MAE grouped by each zone's mean pickups per hour in February 2024:

| Zone volume | Zones | Share of test pickups | Weekly | Linear | GBT |
|---|---:|---:|---:|---:|---:|
| < 1 per hour | 178 | 1.1% | 0.336 | 0.612 | **0.300** |
| 1–10 | 34 | 2.3% | 1.928 | 1.753 | **1.623** |
| 10–50 | 18 | 11.8% | 7.916 | **6.564** | 6.788 |
| 50–100 | 15 | 25.7% | 15.718 | 13.663 | **13.506** |
| ≥ 100 | 18 | 59.1% | 25.793 | **23.817** | 30.974 |

- GBT's highest test prediction is 525.4, while the highest actual count is 846 (linear: 729.3). In the 1,249 test zone-hours with more than 300 pickups, GBT under-predicts by 101.7 on average and linear by 36.7.

Conclusion: GBT has a configuration and capacity limit in high-volume zones, not a bug. It is better than linear regression in low-volume zones. The model was not changed.

## 7. Improvement over baselines (test, February 2024)

| Task | Comparison | Difference in MAE | Change |
|---|---|---:|---:|
| Demand | Linear regression 3.499 − weekly baseline 3.680 | −0.181 pickups | −4.91% |
| Fare | Route median 2.952 − linear regression 6.333 | −$3.381 | −53.38% |

On validation, demand linear regression is 0.764 below the weekly baseline (−18.28%).

## 8. Leakage check

Code references are to [`fullspan_train.py`](../src/taxi_intelligence/models/fullspan_train.py) on `main`. The data checks ran over the 14 cleaned months with a read-only Spark script on 2026-12-03.

| Claim | Code evidence | Data evidence |
|---|---|---|
| No fare training row is on or after 2024-01-01 | `TRAIN` = 2023-01-01..2024-01-01 (line 59); `train = rows.where(_in(pickup, TRAIN))` (line 194) | Recount: 37,292,788 rows (matches `report.json`), earliest pickup 2023-01-01 00:00:00, latest 2023-12-31 23:59:59 |
| No demand training row is on or after 2024-01-01 | `train = data.where(hours(TRAIN))` (line 311) | Recount: 2,259,696 rows, first hour 2023-01-08 00:00, last hour 2023-12-31 23:00 |
| `zone_hour_mean` uses training hours only | `grid.where(hours(TRAIN))` before averaging (line 306) | A train-only profile reproduces all 378,720 saved linear-regression predictions to within 2.3 × 10⁻¹³. A profile over all hours would differ by up to 0.598 pickups. |
| Route medians fit on 2023 only | `percentile_approx` over `train` (lines 200 and 203) | All 44,282 saved medians equal a 2023-only recompute. Only 33,234 equal a recompute that includes Jan–Feb 2024. Overall median $13.50 in both. |
| Fare encoders fit on 2023 only | `make_model_pipeline().fit(train)` (line 205) | The saved `StringIndexer` label order (pickup 261 labels, drop-off 260) equals the 2023 frequency order and not the 14-month order. |
| Lags only look backward | `F.lag("pickups", k)` ordered by hour (line 290) | Over all 2,682,600 grid rows, `lag_k` always equals pickups exactly k hours earlier (0 mismatches for k = 1, 24, 168). The null counts are 263, 6,312 and 44,184, which equals 263 × k. |

Not verified:
- The GBT training row count, which is not stored in the saved model; the code fits GBT on the same `train` frame.
- The demand and fare linear-regression coefficients were not re-fit.
- The live-prediction file (`demand/live-model.json`) holds recorded Jan–Feb 2024 counts. They are used only as backward-looking lag inputs at prediction time, not for training.

## 9. MLflow

Experiment **`DATA 226 full-span training (2023 -> 2024)`** in the local store `mlflow.db` on Kaushik's machine. `mlflow.db` and `mlruns/` are Git-ignored, so teammates must log their own copy. Both runs were logged by [`fullspan_mlflow.py`](../src/taxi_intelligence/experiments/fullspan_mlflow.py) from the saved report, with no retraining. Both have status `FINISHED` and tag `git_commit` `83b41755…` (Kaushik's local commit that became PR #6).

| Run | Params | Metrics | Logged artifacts |
|---|---:|---:|---|
| `fare_fullspan_train2023_test2024` | 49 | 8: MAE and RMSE for both models on validation and test | `report.json`, `model/linear-regression-model`, `model/route-medians.json` |
| `demand_fullspan_train2023_test2024` | 61 | 16: MAE and RMSE for all four models on validation and test | `report.json`, `model/linear-regression-model`, `model/gbt-model`, `model/predictions` |

Shared params include `months` (`2023-01 to 2024-02`), `month_count` 14, `raw_rows` 44,282,376, `accepted_rows` 43,871,310, `uncompressed_gb` 6.37 and the three split windows. The logged metric values match `report.json`.

```bash
PYTHONPATH=src .venv-mlflow/bin/python -m taxi_intelligence.experiments.fullspan_mlflow
.venv-mlflow/bin/mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5001
```

Port 5001 is used because macOS AirPlay Receiver occupies port 5000.

## 10. Tests

Full suite: `python -m unittest discover -s tests/unit` on `main` at `8d4811c`, run on 2026-12-03 in an environment built from the repo locks: Python 3.12.3; `requirements.lock` (PySpark 3.5.6, PyArrow 19.0.1), `requirements.demand-model.lock` (NumPy 2.5.5) and `requirements.api.lock` (FastAPI 0.165.0); Java 17.

| Attempt | Setting | Result |
|---|---|---|
| 1 | Spark workers started a different Python (3.13) | 81 run, 23 errors: `PYTHON_VERSION_MISMATCH`, an environment problem |
| 2 | Workers pinned to the same Python; host timezone America/Los_Angeles; no `/app` folder | 84 run, 7 errors |
| 3 | As in 2, plus `TZ=UTC` and `/app/configs` pointing at the repo's `configs/`, which matches the Docker image | **Ran 84 tests, OK** |

Of the 7 errors in attempt 2, 5 are tests that read hard-coded `/app/configs/...` paths. The other 2 (`test_fare_baseline`, `test_fare_model`) fail only when the process timezone is not UTC; a rerun with `TZ=UTC` passed them. Cause: `F.lit(<datetime>).cast("timestamp_ntz")` in [`fare_baseline.py`](../src/taxi_intelligence/models/fare_baseline.py) (lines 121–122 and 178). See §13.

The documented Docker command in the [Runbook](RUNBOOK.md#run-the-tests) was not run here.

## 11. Delay experiment

**Not rerun on the 2023-trained models.** The spread-versus-concentrated delay experiment ran only on the older January 2024 setup: zones ranked on Jan 1–21, scenarios on Jan 25–31, scored with the January demand models. See the [delay simulation worklog](worklogs/january-demand-delay-simulation.md) and [D-012](DECISIONS.md#d-012--january-batch-delay-pilot). The full-span code has no delay experiment.

## 12. Reproduce

**Train.** Recorded run: `python -m taxi_intelligence.models.fullspan_train` with `SPARK_DRIVER_MEMORY=3g` and `--data-root` pointing at a folder containing `tlc/yellow/yellow_tripdata_YYYY-MM.parquet` (the 14 files) and `reference/taxi_zones/taxi_zone_lookup.csv`, with `configs/` one level above. Add `--reuse-clean` to skip re-cleaning. The Docker form below is **proposed and not yet run end to end**. The compose service is capped at `mem_limit: 3g`, and an earlier version of this job was killed at about 5.3 GB resident memory, so raise the limit first.

```bash
docker compose run --rm -T -v ./src:/app/task-src:ro -e PYTHONPATH=/app/task-src -e SPARK_DRIVER_MEMORY=2g pipeline sh -c \
  "printf '%s\n' 'numpy==2.5.5 --hash=sha256:704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507 --hash=sha256:a0750f2156d53446caca85663d0b65d67214e1664b9050454a731ea1418d176a' > /tmp/np.txt \
   && python -m pip install -q --no-cache-dir --user --require-hashes -r /tmp/np.txt \
   && python -m taxi_intelligence.models.fullspan_train"
```

Then export the live-prediction weights with `python -m taxi_intelligence.models.export_live_demand` (same environment). It reads the cleaned trips and refuses to write if any saved prediction differs from Spark by more than 10⁻⁶. The recorded run reported a maximum difference of 2.27 × 10⁻¹³ over 378,720 rows.

**API** (port 8010, API venv from `requirements.api.lock`):

```bash
PYTHONPATH=src .venv/bin/python -m taxi_intelligence.serving.fullspan_app
```

**Dashboard** (port 8503, UI venv from `requirements.ui.lock`):

```bash
TAXI_FULLSPAN_API_BASE_URL=http://127.0.0.1:8010 PYTHONPATH=src .venv-ui/bin/python \
  -m streamlit run src/taxi_intelligence/dashboard/fullspan_app.py --server.port 8503 --server.address 127.0.0.1
```

On Windows, use `.venv\Scripts\python.exe` and `.venv-ui\Scripts\python.exe`.

**Artifacts** (Git-ignored), `artifacts/fullspan-2023/`: 93 files, 6,212,215 bytes (6.21 MB).

| Path | Bytes |
|---|---:|
| `report.json` | 8,405 |
| `fare/route-medians.json` (44,282 routes) | 833,352 |
| `fare/linear-regression-model/` | 13,076 |
| `demand/linear-regression-model/` | 4,682 |
| `demand/gbt-model/` | 260,263 |
| `demand/predictions/` (Jan–Feb 2024, 378,720 rows) | 4,032,023 |
| `demand/live-model.json` (from `export_live_demand.py`) | 1,060,414 |

Cleaned trips (`<data-root>/fullspan/clean_trips/`, partitioned by `source_month`) are 390,466,634 bytes. They exist only in the cloud workspace where the run executed. No checksummed bundle of the full-span artifacts has been published to the team.

## 13. Open issues

1. **Training environment.** The recorded run executed outside Docker in Claude's cloud workspace. The Docker reproduction (§12) has not been run, and the compose memory cap may be too small.
2. **"Trained on 2023" for demand starts 2023-01-08.** The first week only supplies `lag_168h` history (§2).
3. **Serving choice made with test results visible.** Validation alone agrees, so the reported test figures stand (§5).
4. **GBT is weak in high-volume zones** because of the default `maxBins` 32 (§6). Possible future work: a higher `maxBins`, log-scaled counts, or separate handling of busy zones.
5. **Environment-dependent tests.** 2 tests fail when the process timezone is not UTC (`fare_baseline.py` datetime literals), and 5 assume the Docker `/app/configs` layout (§10). The full-span job avoids the timezone problem with string literals (`_ntz`). *Update 2026-12-03 (follow-up, see the [worklog](worklogs/ci-and-stale-docs.md)):* the 2 timezone-dependent tests are fixed and the full suite passes under `America/Los_Angeles`; the 5 `/app` tests still need the Docker layout, which the new CI workflow reproduces with a symlink.
6. **Dataset size labels.** "6.37 GB" is the decoded in-memory size; the same files are 1.19 GB as uncompressed Parquet column chunks, the measure used in earlier docs (§1). PR #5's title says "6.6 GB", which no check here reproduces. The course guideline's "~10 GB uncompressed" does not say which measure it means.
7. **Kafka replay and delay experiment** still use the older January 2024 models (D-005, D-012) and were not run on the full-span models.
8. **MLflow store is local** to Kaushik's machine (§9).
9. **Live prediction tab (PR #8)** exists in code (`serving/live_demand.py`, `/fullspan/demand/live`, dashboard tab "Live prediction") but needs `demand/live-model.json`. That file requires the cleaned trips to regenerate.
