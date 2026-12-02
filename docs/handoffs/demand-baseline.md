# January weekly demand baseline handoff

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02.

Owner area: demand modeling (Kaushik). Run on 2026-12-02 with Claude Code assisting. Status: **PASS** in Docker on the real January data. Changes are local and uncommitted.

This file also serves as the task worklog. Per the task scope, the shared handoff, contracts, status and runbook were not edited.

## Plan and acceptance

1. Read only the pinned hourly publication and verify its report checksum, identity, file inventory, schema, grid and counts.
2. Predict each target zone-hour with the same zone's count exactly seven days earlier on the `timestamp_ntz` clock.
3. Require one output row per target zone-hour from the lag join. Label every excluded row with one reason.
4. Publish eligible keys and predictions to a new identity-scoped directory with staged and published readback.
5. Check with fixtures, the real input, a rerun, verify-only and an independent recomputation.

## Branch and starting state

Branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. The checkout already held uncommitted ingestion, validation, hourly, delay-simulation, fare and documentation work. No demand baseline or demand model code existed.

## Files changed

- [baseline.py](../../src/taxi_intelligence/models/demand/baseline.py) (new)
- [test_demand_baseline.py](../../tests/unit/test_demand_baseline.py) (new, five fixtures)
- This handoff (new)

## Input

`data/demand/yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/hourly/` with sibling `report.json`, SHA-256 `b11e974a97eeb3860b97b88ba699d0b6d89a85f049e865f4a3edb76f46273f00`. It has 195,672 zone-hours (263 zones, 744 hours), 2,952,588 pickups, 119,463 covered zeros and no missing hours.

## Method

| Item | Rule |
|---|---|
| Prediction | `pickup_count` for `(zone_id, target_hour - INTERVAL '7' DAY)` |
| Splits by target hour | train/history Jan 1–21, validation Jan 22–24, test Jan 25–31; end dates are exclusive at the next midnight |
| Covered zero | Valid history; predicts 0 |
| Missing prediction | The lag row is before the input, absent, not `covered`, or has a null count |
| Scored row | Covered target with a non-null prediction |
| MAE | Mean absolute error, in pickups per zone-hour, over scored rows |

Exclusion reasons are applied in this order, one per row: `target_unavailable`, `lag_before_input`, `lag_absent`, `lag_uncovered`, `lag_unavailable`. Jan 1–7 is weekly lag warm-up.

**Availability assumption.** A covered historical count from one week before the target hour is assumed to be available by the forecast issue time, which is the start of the target hour. The TLC input has no arrival timestamps, so this is not verified. Validation predictions use Jan 15–17 counts. Test predictions use Jan 18–24 counts, including the validation days.

## Commands

From the repository root, with the pinned hourly batch present:

```powershell
docker compose build pipeline
docker compose run --rm -T pipeline python -m taxi_intelligence.models.demand.baseline
docker compose run --rm -T pipeline python -m taxi_intelligence.models.demand.baseline --verify-only
docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p "test_demand_baseline.py" -v
```

The first run reports `published`; an unchanged rerun reports `reused`. The output identity includes the module's code hash and the Spark settings, so a code change publishes a new batch beside the old one. If a `.lock` file or a batch without `report.json` remains, inspect it before retrying.

## Output

`data/demand/baseline/yellow/year=2024/month=01/v1/batch=1bcc19788217afd23a681fad/`

- `predictions/`: one Parquet part, 289,963 bytes, 151,488 eligible rows across all three splits.
- `report.json`: input lineage, assumption, split results, schema and file inventory. SHA-256 `a065c16b31d9a49a3a653e0acdf6044e8b122a66e9a212d9dda73b410cffc4b6`.
- Module SHA-256 `db64cc02a3731da3d45d34d07d6f24a0fc4d58fb9a6d14c91eb879a5a504b3f6`. Spark 3.5.6, `local[2]`.

| Column | Type | Meaning |
|---|---|---|
| `split` | `string` | `train`, `validation` or `test` |
| `zone_id` | `int` | TLC geographic pickup zone |
| `target_hour` | `timestamp_ntz` | Start of the predicted hour |
| `lag_hour` | `timestamp_ntz` | `target_hour` minus seven days |
| `predicted_pickup_count` | `bigint` | Baseline prediction |
| `actual_pickup_count` | `bigint` | Target count, for evaluation only; never a model input |

Excluded rows are counted in the report and are not written to `predictions/`. The output is Git-ignored local data.

## Results

| Split | Target rows | Scored | Excluded (missing prediction) | MAE (pickups per zone-hour) |
|---|---:|---:|---:|---:|
| validation, Jan 22–24 | 18,936 | 18,936 | 0 | **3.9468** |
| test, Jan 25–31 | 44,184 | 44,184 | 0 | **2.9797** |
| train/history, Jan 1–21 (reference) | 132,552 | 88,368 | 44,184 | 4.4591 |

All 44,184 exclusions are `lag_before_input` for Jan 1–7. The other exclusion reasons are zero in the real data, so the absent, uncovered and unavailable paths are exercised only by fixtures.

Zeros are common: 11,766 of the validation predictions and 26,750 of the test predictions are 0. The MAE is an unweighted mean over all zone-hours, so quiet zones weigh as much as busy ones. Differences between splits were not analyzed. Jan 15, a lag day for validation, was a US federal holiday.

## Checks run

- Five new fixtures passed in Docker: exact zone and seven-day match, covered zero, each exclusion reason, NTZ clock preserved across a March DST date under a Los Angeles session zone, duplicate keys rejected, split boundaries, MAE and out-of-range targets.
- A fixture found that `F.lit(datetime).cast("timestamp_ntz")` shifted split boundaries under a non-UTC session. The module now builds NTZ literals from ISO strings. Another failure was a wrong fixture count, which was corrected.
- The full unit suite passed 37 tests before a final one-line Ruff reformat of the module. The five baseline fixtures passed again after it.
- The real run passed the join check: target rows, joined rows and distinct joined keys are equal, with unique keys on both sides. Published readback matched the recomputed predictions in both directions.
- A rerun returned `reused` and `--verify-only` returned `verified`. Paths, sizes, modification times and SHA-256 values of the input and baseline output files were unchanged across both.
- A separate PyArrow script recomputed the lag from the hourly Parquet. All 151,488 saved keys, predictions and actuals matched, as did the counts and MAE. Absolute error sums were 74,736 (validation) and 131,657 (test). The script was temporary and is not in the repository.
- Ruff 0.17.6 check and format check passed on both new Python files, installed in a temporary directory because it is not on this machine's path.
- An earlier batch from the unformatted module, published during this run, produced the same results and was removed.

## Next step

For the later model run: score on the saved `(zone_id, target_hour)` keys, selecting `split = 'validation'` for tuning and `split = 'test'` once for the final comparison. If the model cannot score some of those keys, recompute the baseline MAE on the shared subset and report both row counts. Do not use `actual_pickup_count` as a feature.

Not done here: model training, MLflow logging (tracking is pending), delay-scenario scoring and weekly fallback comparison, API and replay. When shared documents are free to edit, add the command to the runbook and link these results from status and the [team handoff](demand-and-serving.md#kaushik--demand-model-evaluation-and-serving).
