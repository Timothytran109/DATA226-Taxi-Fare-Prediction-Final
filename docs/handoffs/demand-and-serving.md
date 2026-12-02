# Team 6 demand, fare, and serving handoff

Tim approved the implementation choices below. Each owner should confirm their interface and record progress here. Target repo location: `docs/handoffs/demand-and-serving.md`.

## Current teammate handoff

The [teammate index](../START_HERE.md) and [demo runbook](../RUNBOOK.md#teammate-demo-and-reproduction) supersede the historical next-step language below. January serves saved weekly demand and plain route-median fare through the combined app; the Kafka replay is separate. February GBT and route-and-time fare are completed offline comparisons. The fare replacement needs March confirmation, a new export, and API time handling before adoption.

## Original handoff context

Read `AGENTS.md`, then `docs/PROJECT.md`, `docs/CONTRACTS.md`, `docs/DECISIONS.md`, and the Runbook. Verified evidence lives in `docs/worklogs/january-trip-validation.md` and `notebooks/01_ingestion_results.ipynb`.

January ingestion, profiling, and Spark validation passed in Docker. Input 2,964,624; accepted 2,952,588; quarantined 12,036 (18 outside January and 12,018 non-geographic pickup zones). Raw data and its receipt were preserved. The last verified worklog identifies branch `tim/data-profiling` at base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`; the validation edits were uncommitted at that checkpoint. Make sure the shared checkout includes those changes before running the commands.

Pinned report: `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/report.json`. Use the accepted output from this exact batch or the equivalent batch produced by the shared checkout and recorded in its report. Generated data is ignored by Git. Avoid scanning all batch directories together.

From the repo root, the verified entry points were:

~~~sh
docker compose build pipeline
docker compose run --rm pipeline taxi-ingest
docker compose run --rm pipeline python -m taxi_intelligence.processing.zones
docker compose run --rm pipeline python -m taxi_intelligence.processing.batch
~~~

## Verified January hourly targets

- Checkout `tim/data-profiling` at base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`, with local validation and hourly aggregation edits. The generated files are in the local Docker data mount.
- Actual input `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/accepted/`. Its sibling report records run `70461860-c10a-4f86-853f-1debd8923ac3` and has SHA-256 `e5c77c16a8815472ffee52f0267fa25a57d68af733bef1fdb6a0db068d2c381d`.
- Actual output `data/demand/yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/hourly/`. The four Parquet parts total 159,526 bytes. The sibling `report.json` has SHA-256 `b11e974a97eeb3860b97b88ba699d0b6d89a85f049e865f4a3edb76f46273f00` and records lineage and coverage. The TLC lookup SHA-256 is `1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed`.

Reproduce or verify from the repository root with the pinned validation batch present:

~~~powershell
docker compose build pipeline
docker compose run --rm -T pipeline python -m taxi_intelligence.features.zone_hourly
docker compose run --rm -T pipeline python -m taxi_intelligence.features.zone_hourly --verify-only
~~~

Use the exact reported batch directory. See the [runbook](../RUNBOOK.md#january-hourly-pickup-targets) for regenerating the validated input if the pinned report is absent.

The [schema](../CONTRACTS.md#january-hourly-demand-targets-v1) is `zone_id int`, `pickup_hour timestamp_ntz`, `pickup_count bigint`, and `coverage_status string`. `pickup_count` is the target for the hour starting at `pickup_hour`. The count of zero means no recorded pickups for a covered zone-hour. A known uncovered hour has status `missing` and a null count.

| zone_id | pickup_hour | pickup_count | coverage_status |
|---:|---|---:|---|
| 1 | 2024-01-01 00:00:00 | 0 | covered |
| 4 | 2024-01-01 00:00:00 | 25 | covered |
| 263 | 2024-01-31 23:00:00 | 53 | covered |

All 25 Docker unit tests passed, including three new fixtures for NTZ boundaries, accepted count and eligibility checks, duplicate keys, and zero versus missing. Real Spark staged and published readback, fresh-container reuse, and explicit verify-only readback passed. A separate PyArrow readback reaggregated the accepted input and matched every zone-hour. It confirmed 195,672 unique rows across 263 zones and 744 hours, with 119,463 covered zeros, 76,209 positives, and zero missing cells. The sum of 2,952,588 matched the separately read accepted count. Source and output files retained identical hashes and modification times during rerun and verify-only. See the [worklog](../worklogs/january-demand-hourly.md#verification-evidence).

The January dataset is ready for the baseline. The monthly file establishes input coverage for the experiment and may omit real pickups. The file supplies no arrival timestamps to verify what was available at a historical issue time. Broader timezone/DST rules remain open.

## Tim — shared inputs, experiment, and replay

The batch delay pilot ran in Docker on `tim/data-profiling` at base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb` with local hourly and simulator changes. It used the exact `data/demand/yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/hourly/` publication and sibling report described above.

```powershell
docker compose build pipeline
docker compose run --rm -T pipeline python -m taxi_intelligence.features.delay_simulation
docker compose run --rm -T pipeline python -m taxi_intelligence.features.delay_simulation --verify-only
```

Actual publication:

- Full scenario and evaluation rows `data/demand/delay-simulation/yellow/year=2024/month=01/v1/batch=d68438c84a988999363ebfa0/scenarios/`.
- Scoring inputs `data/demand/delay-simulation/yellow/year=2024/month=01/v1/batch=d68438c84a988999363ebfa0/scoring/`.
- Sibling report `report.json`, SHA-256 `1565c825997446b1a95a5f66adf65675666c7fd32e92f02c4ce53809ef62b5b6`. It lists each issue hour's requested budget, covered capacities, equal realized delays, shortfall, and affected zone counts.

The Jan 1–21 covered pickup ranking froze zone IDs **132, 161, 237, 236, 230, 142, 186, 162, 138, 239**, in rank order, with ties by ascending ID. The Jan 25–31 pilot used seed 226 and sampled distinct ordinal slots in zone count ranges. Spread used all covered zones and concentrated used the ten selected zones. Each issue hour requested the floor of 10% of preceding-hour pickups, capped by the smaller scenario capacity. Withheld history became available one issue hour later.

| Scenario | Rows | Withheld pickups | Affected zone-hours | Distinct affected zones |
|---|---:|---:|---:|---:|
| complete | 44,184 | 0 | 0 | 0 |
| spread | 44,184 | 69,794 | 8,730 | 220 |
| concentrated | 44,184 | 69,794 | 1,631 | 10 |

Spread affected 13–74 zones per issue hour and concentrated affected 6–10. Each treatment requested 70,442 pickups in total, with a shortfall of 648 across eight hours. Real Spark and independent PyArrow readback verified matching keys, identical withheld totals for both treatments at every issue hour, nonnegative observed counts, unchanged targets and weekly lags, and next-hour restoration. The full suite passed 31 tests, including six simulation fixtures. Fresh-container reuse and verify-only passed, with identical input and output file hashes and modification times.

The [full schema](../CONTRACTS.md#january-batch-delay-simulation-v1) includes `scenario` and coverage statuses as strings, `zone_id` as int, `issue_hour` and `target_hour` as timestamp_ntz, and pickup counts as bigint. It includes `observed_previous_hour_pickup_count`, `restored_two_hours_ago_pickup_count`, `weekly_lag_pickup_count`, and the boolean `simulated_incomplete_history`. Only the full scenario Parquet carries `target_pickup_count`, `target_coverage_status`, and `delayed_pickup_count`. The target count and coverage are evaluation-only. Delays and the incomplete-history flag are simulated.

No Docker, source or scenario publication blocker remains. Actual arrival times are unavailable, so this pilot describes simulated availability. Replay can follow after batch scoring. See the [worklog](../worklogs/january-demand-delay-simulation.md) and [runbook](../RUNBOOK.md#january-batch-delay-simulation).

## Kaushik — demand model, evaluation, and serving

**Next step for Kaushik.** Score all three scenarios from `scoring/` with the same frozen model, preprocessing and explicit feature list. Compare each with the same-zone, same-clock-hour prior-week fallback on identical eligible `(zone_id, target_hour)` keys, where targets, the weekly lag and all compared predictions are available. Use the simulated flag for fallback routing. Join the evaluation-only target from `scenarios/` after scoring, keyed by scenario, zone and issue/target hour. Report MAE in pickups per zone-hour and paired eligibility counts. If reporting an affected subset, fix it from the union of the simulated treatment flags and use that same subset for all comparisons.

Use Jan 1–21 for training/history, Jan 22–24 for validation, and Jan 25–31 for final test. Jan 1–7 supplies the weekly lag for Jan 8–14, and its own weekly lag falls outside January. Covered zero is valid history. When a weekly lag is absent or unavailable, leave the fallback prediction missing and record the excluded rows. The January pilot assumes covered historical lag values are available by the designated issue time except for the simulated withholding. Scoring requires a frozen model from the modeling workstream.

Later demand and serving work:

- Train one Spark MLlib model with calendar, recent pickup, and weekly pickup features. Compare with the count for the same zone and hour one week earlier. Log the data identity, split, feature definitions, and metrics in MLflow.
- Report MAE in pickups per zone-hour for all test rows and for a fixed affected subset shared by the compared scenarios. Test weekly fallback where the simulator flags incomplete history. Compare model and fallback on the same rows and label the flag and delays as simulated.
- Publish request and response fixtures before completing FastAPI. Spark scoring inputs include zone ID, issue and target hours, agreed pickup history, and availability. API output includes zone ID, issue and target hours, scenario, and predicted pickups. Include actual pickups only where available for historical comparison. Agree on the exact history fields, timestamp representation, and missing/error responses with Tim and Tramy.

## Tramy — fare baseline and Streamlit

- Use pickup zone, drop-off zone, and requested time to estimate pre-trip metered fare in USD (`fare_amount`). Agree on invalid fare and drop-off eligibility rules and report affected rows. Use a historical median by route with a broader median for unseen routes. Evaluate one model against that baseline on a chronological split using MAE in dollars. Compute baseline medians from training data only.
- Build one page with a fare form and demand chart. Use labeled fixtures and a configurable API base URL. The fare request carries pickup zone, drop-off zone, and requested time. Its response carries the USD estimate. Handle missing data and errors explicitly. Show one historical example with complete-history and delayed-history forecasts beside the actual count.

## Resume and ship

The January hourly and batch scenario publications are verified in this checkout. The frozen-model and weekly fallback comparison uses the scoring inputs and January split above. Each owner records subsequent branch, inputs, commands, checks, and results here or links the corresponding worklog.

For the group submission, capture one measured demand comparison, one fare evaluation, a local demo, and the evidence for the report and deck. The retraining scheduler remains a team scope decision. If deferred, record the agreement and notify the instructor as applicable.
