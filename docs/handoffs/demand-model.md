# January demand model handoff

For current commands and serving defaults, see the [teammate demo](../RUNBOOK.md#one-demo-sequence). The dated notes below record the original work. Follow-up: published on `tim/data-profiling` on 2026-12-02.

Owner area: demand modeling (Kaushik). Run on 2026-12-02 with Claude Code assisting. Status: **run PASS, model underperforms**. Training and batch scoring ran and verified in Docker on the real data. On the test week the model is **worse than the weekly baseline**: 3.4851 against 2.9797 MAE with complete history. Changes are local and uncommitted.

**All delays and the incomplete-history flag are simulated.** The TLC input has no arrival timestamps.

This file also serves as the task worklog. Shared documents were not edited.

## Starting state

Branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. The checkout holds uncommitted ingestion, validation, hourly, delay-simulation, weekly-baseline, fare and February-ingestion work from this and other agents. It was preserved. A fare-model container was running on the shared pipeline image at the start of this task.

## Plan

1. Add `models/demand/model.py` and a focused fixture. Do not edit shared documents, Docker files or other modules.
2. `train`: verify the pinned hourly and weekly-baseline batches, build lag features from the hourly grid, fit on target hours Jan 8–21, report validation (Jan 22–24), then save and freeze the pipeline. No test target is used.
3. `score`: verify the frozen model and the pinned delay batch, check offline feature parity with the `complete` scoring slice, predict all three `scoring/` slices, save predictions, and only then join labels from `scenarios/`.
4. Check unique keys, paired row counts, parity, rerun, verify-only, report readback and an independent recomputation in Docker on the real data.

## Choices fixed before any test scoring

These were recorded here before code was written, and none changed after results were seen.

| Item | Choice |
|---|---|
| Regressor | One Spark `LinearRegression`, squared error, no regularization, no tuning or model selection |
| Preprocessing | Saved inside the pipeline; fitted stages see training rows only |
| Output | Raw prediction clipped at zero inside the pipeline |
| Unavailable history | A count that is null or not `covered` gets no model prediction; it is never filled with zero |
| Paired eligibility | Covered target, saved weekly prediction, and a model prediction in all three scenarios |
| Affected subset | Eligible keys with `simulated_incomplete_history` true in `spread` or `concentrated` |
| Fallback policy | Per treatment, use the saved weekly prediction when that treatment's simulated flag is true |
| Replay example | Eligible `concentrated`-flagged key with the largest withheld previous-hour count; ties by earlier hour, then lower zone ID. Chosen from scoring inputs, not from errors |
| Tracking | The project has no MLflow setup, so record JSON |

## Features

The pipeline takes `target_hour` (`timestamp_ntz`) and three count/coverage pairs, named as in `scoring/`. Calendar fields come from the NTZ clock.

| Order | Feature | Source | Encoding | Coefficient |
|---:|---|---|---|---:|
| 1 | `hour_of_day` | `hour(target_hour)`, 0–23 | one-hot, hour 23 is the reference | -1.15 to 4.47 |
| 2 | `day_of_week` | `weekday(target_hour)`, 0 = Monday | one-hot, Sunday is the reference | -0.40 to 0.66 |
| 3 | `previous_hour_count` | `observed_previous_hour_pickup_count` if `previous_hour_coverage_status` is `covered` | raw | 0.7571 |
| 4 | `two_hours_ago_count` | `restored_two_hours_ago_pickup_count` if `two_hours_ago_coverage_status` is `covered` | raw | -0.1459 |
| 5 | `weekly_lag_count` | `weekly_lag_pickup_count` if `weekly_lag_coverage_status` is `covered` | raw | 0.3950 |

The intercept is -1.4674. Covered zero stays zero. Zone ID, the actual count, scenario name, withheld count and simulated flag are not features. The scenario name and flag are removed before rows reach the pipeline and reattached to the predictions afterward.

## Files changed

All new:

- [model.py](../../src/taxi_intelligence/models/demand/model.py), SHA-256 `ca37f13fae4a39a169c3d35cfeabd0af1e3a500e0caa0671c368268e26ce1988`
- [test_demand_model.py](../../tests/unit/test_demand_model.py), three fixtures
- [requirements.demand-model.lock](../../requirements.demand-model.lock), the hash-pinned NumPy 2.5.5 line from the notebook lock
- This handoff

## Runtime and commands

Spark MLlib needs NumPy, which the shared pipeline image lacks. Each run mounts `src/` read-only and installs the pinned wheel into a disposable container, so it needs network access to the package index. The shared image was **not rebuilt** for this task. No other Claude session was reachable for coordination.

PowerShell, from the repository root, with the pipeline image built and the three pinned batches present:

```powershell
$run = @('compose','run','--rm','-T','-v','./src:/app/task-src:ro','-v','./requirements.demand-model.lock:/app/requirements.demand-model.lock:ro','-e','PYTHONPATH=/app/task-src','pipeline','sh','-c')
$setup = 'python -m pip install -q --no-cache-dir --user --require-hashes -r /app/requirements.demand-model.lock'
docker @run "$setup && python -m taxi_intelligence.models.demand.model train"
docker @run "$setup && python -m taxi_intelligence.models.demand.model score"
docker @run "$setup && python -m taxi_intelligence.models.demand.model train --verify-only"
docker @run "$setup && python -m taxi_intelligence.models.demand.model score --verify-only"
```

Tests add the test mount:

```powershell
$test = @('compose','run','--rm','-T','-v','./src:/app/task-src:ro','-v','./tests:/app/tests:ro','-v','./requirements.demand-model.lock:/app/requirements.demand-model.lock:ro','-e','PYTHONPATH=/app/task-src','pipeline','sh','-c')
docker @test "$setup && python -m unittest discover -s /app/tests/unit -p test_demand_model.py -v"
```

Without NumPy the demand model test module reports itself skipped.

A first run reports `published`; an unchanged rerun reports `reused`. Batch identities include the code hash, so any change to `model.py` needs a new `train` before `score`. Inspect a leftover `.lock` file or a batch without `report.json` before retrying.

## Inputs

| Input | Path under `data/demand/` | Report SHA-256 |
|---|---|---|
| Hourly counts | `yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/hourly/` | `b11e974a97eeb3860b97b88ba699d0b6d89a85f049e865f4a3edb76f46273f00` |
| Weekly baseline | `baseline/yellow/year=2024/month=01/v1/batch=1bcc19788217afd23a681fad/predictions/` | `a065c16b31d9a49a3a653e0acdf6044e8b122a66e9a212d9dda73b410cffc4b6` |
| Delay scenarios | `delay-simulation/yellow/year=2024/month=01/v1/batch=d68438c84a988999363ebfa0/` (`scoring/`, then `scenarios/` for labels) | `1565c825997446b1a95a5f66adf65675666c7fd32e92f02c4ce53809ef62b5b6` |

## Artifacts

Both locations are Git-ignored local data.

**Frozen model:** `artifacts/demand-model/yellow/year=2024/month=01/v1/batch=faf2bdb5258f3dfa4a37418d/`

- `pipeline/`: Spark `PipelineModel` (SQL feature step, fitted one-hot encoder, assembler, linear regression, zero clip). Load with `PipelineModel.load`; it needs Spark 3.5.6 and NumPy.
- `report.json`: identity, features, parameters, coefficients, row counts, validation metrics and file inventory. SHA-256 `539b132106604af4f4f9a9839113c254ed5fe7c7d57d1537a2790b160bb151b2`. Frozen at `2026-12-02T08:43:57Z`, before the scoring batch was written at `08:45:35Z`.

**Scores:** `data/demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052/`

- `predictions/`: 132,552 rows, one per `(scenario, zone_id, target_hour)`, written before labels were joined. Holds `model_prediction`, the previous-hour count seen and the simulated flag; no actuals.
- `comparison/`: 44,184 rows, one per `(zone_id, target_hour)`, with `actual_pickup_count`, all six policy predictions, previous-hour counts, flags, `affected` and `exclusion_reason`.
- `report.json`: metrics, counts, parity, example, schemas and inventory. SHA-256 `4be1dc23289c64e65f8b14bde1181080d64f1014e34bb81bb202846a3f24fcbd`.

## Results

MAE is in pickups per zone-hour. Lower is better.

### Training and validation

| Item | Rows |
|---|---:|
| Warm-up Jan 1–7, not used | 44,184 |
| Training Jan 8–21 | 88,368 |
| Validation Jan 22–24, all scored | 18,936 |

Validation MAE: model **3.5892**, weekly baseline **3.9468** on the same rows.

### Test, Jan 25–31

All 44,184 keys were eligible; zero were excluded for target, weekly or model history. The affected subset has 8,863 keys (8,730 flagged under spread, 1,631 under concentrated, 1,498 under both).

| Policy | All 44,184 keys | Minus weekly | Affected 8,863 keys | Minus weekly |
|---|---:|---:|---:|---:|
| Weekly baseline | **2.9797** | 0 | **12.5817** | 0 |
| Model, complete history | 3.4851 | +0.5054 | 13.2667 | +0.6849 |
| Model, spread delay | 3.5368 | +0.5570 | 13.5242 | +0.9425 |
| Model, concentrated delay | 3.8350 | +0.8553 | 15.0110 | +2.4292 |
| Spread with weekly fallback | 3.3531 | +0.3733 | 12.6083 | +0.0265 |
| Concentrated with weekly fallback | 3.3794 | +0.3997 | 12.7398 | +0.1581 |

| MAE difference | Spread, all | Spread, affected | Concentrated, all | Concentrated, affected |
|---|---:|---:|---:|---:|
| Delayed minus complete | +0.0517 | +0.2575 | +0.3499 | +1.7443 |
| Fallback minus no fallback | -0.1837 | -0.9159 | -0.4556 | -2.2711 |

Each treatment's own flagged keys, a diagnostic that is not paired across treatments:

| Own flagged keys | Rows | Weekly | Model, complete | Model, delayed |
|---|---:|---:|---:|---:|
| Spread | 8,730 | 12.7076 | 13.3760 | 13.6374 |
| Concentrated | 1,631 | 24.2336 | 27.0965 | 36.5751 |

### Reading the results

- The simulated delays make the model worse, and concentrating the same withheld volume in ten zones hurts more.
- Fallback lowers MAE under both treatments, but neither fallback policy beats using the weekly baseline everywhere. The weekly baseline also beats the model with complete history on the flagged keys, so the fallback gain is not purely a recovery from delay.
- The validation advantage did not carry over to the test week.

### Post-hoc diagnostics

Computed after test scoring to explain the result. Nothing was changed because of them.

| Test keys by weekly lag count | Rows | Model MAE, complete | Weekly MAE | Model RMSE | Weekly RMSE |
|---|---:|---:|---:|---:|---:|
| All | 44,184 | 3.4851 | 2.9797 | 10.35 | 10.32 |
| 0 | 26,750 | 0.7384 | 0.2059 | 1.20 | 0.65 |
| 1–20 | 11,689 | 2.3748 | 2.0755 | 3.97 | 3.59 |
| Over 20 | 5,745 | 18.5334 | 17.7349 | 28.01 | 28.12 |

About two thirds of the all-key MAE gap comes from keys with a zero weekly lag. The model has additive calendar terms and no zone or scale term, so a zone with no recent pickups can still get a few predicted: for all-zero history at 07:00 on a Tuesday the coefficients give about 3.2. On validation the weekly baseline's RMSE was 14.89 against the model's 11.02, so that week had larger weekly-lag misses. The cause was not analyzed; its lag days include the Jan 15 holiday.

## Replay demo example

**Simulated delay.** Zone 161 (Manhattan, Midtown Center), target hour `2024-01-25T19:00:00`. Two-hours-ago count 580, weekly lag 606, actual pickups **533**.

| History | Previous-hour count seen | Model prediction | With weekly fallback |
|---|---:|---:|---:|
| Complete | 634 | 633.0 | not flagged |
| Spread delay | 579 | 591.3 | 606 |
| Concentrated delay | 455 | 497.4 | 606 |

Use it to show how withheld pickups move the forecast and how routing switches to the weekly value. It was chosen by the largest withheld count, not by error, and is not typical: here the model overpredicted with complete history, so the delayed forecasts happen to land closer to the actual. Do not present it as delay improving accuracy; the tables above show the opposite overall.

## Checks run

- Three new fixtures passed in Docker: offline lags and missing warm-up history, covered zero, null and uncovered history left unpredicted, NTZ calendar fields under a Los Angeles session zone, pipeline save/reload, feature list, scenario routing, fallback, affected union, paired exclusions and duplicate keys.
- The full unit suite, including other agents' tests as they stood then, passed 44 tests with NumPy installed.
- Feature parity: offline features for all 44,184 test keys equaled the `complete` scoring slice in both directions across identifiers and all six history columns, and gave identical predictions.
- The jobs checked unique keys, identical keys across scenarios, equal paired row counts, matching labels across scenarios and baseline actuals, and identical predictions to complete history wherever a treatment was not flagged. Weekly MAE on all test keys matched the baseline report.
- `train` and `score` published, then reported `reused`; both `--verify-only` runs reported `verified`. Verify-only reloads the saved pipeline and recomputes the report. Model, score and input files kept identical sizes, modification times and SHA-256 values across the reruns.
- A separate PyArrow script, using only the reported coefficients, confirmed that they satisfy the least-squares conditions on exactly the 88,368 Jan 8–21 rows (largest relative gradient about 1e-15), reproduced all 132,552 predictions within about 1e-13, and matched the overall and affected MAE for all six policies. It also produced the post-hoc table. The script was temporary and is not in the repository.
- Ruff 0.17.6 check and format check passed on both new Python files; `git diff --check` passed.

## Blockers and limitations

- No blocker remains for this batch run.
- The model should not replace the weekly baseline on this evidence.
- One week of test data, two weeks of training and one month of source data. No uncertainty estimate.
- MLflow is not set up; the two JSON reports are the experiment record and no run IDs exist.
- NumPy is not in the shared pipeline image. Any consumer of the saved pipeline needs Spark and NumPy; settle this before serving.
- Availability of non-delayed history at issue time is assumed. The delay pattern perturbs only the immediately previous hour.

## Next step

Decide with the team whether the demo serves the weekly baseline and shows the model as a comparison. A model revision (for example an absolute-error objective, or zone or scale features) should be selected on training and validation data only. The Jan 25–31 results have now been seen, so a new final claim needs a fresh held-out period. Kafka, FastAPI, Streamlit, the runbook, status and [team handoff](demand-and-serving.md#kaushik--demand-model-evaluation-and-serving) updates were left for later.
