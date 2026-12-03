# DATA 226 teammate start here

**Final results: [Final results](FINAL_RESULTS.md)** (14-month run, authoritative). Scope: [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models). Demo: [run-sheet](DEMO_RUNSHEET.md); setup and commands: [Runbook](RUNBOOK.md#full-span-models-final). This page is the index for teammates and future agents. All verified work, earlier and final, is on `main`; the January/February work was merged from `tim/data-profiling` in PR #3.

## Research question

How well can reproducible, forecast-time estimates of recorded Yellow Taxi pickups and pre-trip metered fares improve on simple chronological baselines? For demand, compare equal-volume spread and concentrated simulated delays to test whether the location of missing recent history changes the forecast error. Observed pickups measure recorded activity. TLC provides no arrival timestamps, so the delay experiment varies availability synthetically.

## Final results — 14-month run (2026-12-03)

Models train on all of 2023, validate on January 2024 and test on February 2024. The dataset is 14 months (2023-01 to 2024-02) of NYC TLC Yellow Taxi trips. Headline test results are below; every figure, definition and check is in [Final results](FINAL_RESULTS.md).

| Item | Value (test = February 2024) | Detail |
|---|---|---|
| Dataset | 44,282,376 raw trips; 43,871,310 accepted; 6.37 GB decoded in memory (1.19 GB as Parquet column chunks, 0.74 GB on disk) | [§1](FINAL_RESULTS.md#1-dataset) |
| Demand MAE (pickups per zone-hour) | Linear regression **3.499** (served); weekly 3.680; GBT 3.768; previous-hour 4.494 | [§4](FINAL_RESULTS.md#4-demand-results) |
| Fare MAE (USD per trip) | Route median **2.952** (served); linear regression 6.333 | [§3](FINAL_RESULTS.md#3-fare-results) |
| Leakage | No training row on or after 2024-01-01; train-only profile, medians and encoders; backward-only lags | [§8](FINAL_RESULTS.md#8-leakage-check) |

## What teammates can show

The **final demo** is the full-span FastAPI app (`serving/fullspan_app.py`, port 8010) and its Streamlit dashboard (`dashboard/fullspan_app.py`, port 8503), with tabs Demand forecast, Live prediction, Fare estimate and Model scorecard. See the [run-sheet](DEMO_RUNSHEET.md).

*Earlier history (January/February 2024):* one combined FastAPI app serves saved January weekly demand forecasts with actuals and simulated comparisons, and January plain route-median fares. Fare uses pickup and drop-off geography. Requested time is accepted and currently has no effect. The two Streamlit pages call this API. The isolated Midtown Center Kafka/Spark replay scores a frozen January model in a separate process. The dashboard does not consume its stream. The February GBT and route-and-time fare rule are offline experiments.

## Verified research record

Final run (14 months), with owners from Git history:

| Component | Observed outcome | Evidence and owner |
|---|---|---|
| 14-month cleaning and quarantine | Per-month raw, accepted and quarantined counts, recounted in Spark | Kaushik (job), on Tim's validation rules · [§1](FINAL_RESULTS.md#1-dataset) |
| Demand and fare models | Validation and test MAE/RMSE for six models; model-selection check | Kaushik · [§3–§5](FINAL_RESULTS.md#3-fare-results) |
| GBT investigation | Worse overall on test; weak in the busiest zones because of `maxBins` 32; no bug found | Kaushik · [§6](FINAL_RESULTS.md#6-gbt-sanity-check) |
| Full-span API, dashboard, live prediction | Verified locally; live prediction reproduces Spark's batch predictions | Kaushik · [§12](FINAL_RESULTS.md#12-reproduce) |
| MLflow | Two full-span runs in a local store | Kaushik · [§9](FINAL_RESULTS.md#9-mlflow) |

### Earlier history: January/February 2024 record

These results use smaller windows and are **not** the final results.

| Component | Observed outcome | Evidence and owner |
|---|---|---|
| January validation | 2,964,624 raw; 2,952,588 accepted; 12,036 quarantined | Tim · [validation](worklogs/january-trip-validation.md) |
| February validation | 3,007,526 raw; 2,996,418 accepted; 11,108 quarantined | Tim · [second-month pilot](worklogs/february-ingestion-validation-pilot.md) |
| Hourly grids | 263 zones. January 195,672 keys, 119,463 covered zeros. February 183,048 keys, 109,878 covered zeros. No missing hours in these publications. Exact 1-, 2- and 168-hour joins checked across the boundary. | Tim and Kaushik · [January](worklogs/january-demand-hourly.md), [February](handoffs/demand-gbt.md#hourly-verification) |
| January demand, Jan 25–31 | Weekly 2.9797 vs. linear 3.4851 MAE on 44,184 keys. Spread 3.5368 and concentrated 3.8350. Weekly fallback lowered delayed-model error to 3.3531 and 3.3794 respectively. | Kaushik · [weekly baseline](handoffs/demand-baseline.md), [linear comparison](handoffs/demand-model.md#results) |
| January delay design | Each treatment withheld 69,794 pickups with matched hourly budgets. Spread affected 8,730 zone-hours and concentrated 1,631. | Tim · [simulator](worklogs/january-demand-delay-simulation.md) |
| February demand, Feb 22–29 | Frozen GBT 3.4340 vs. weekly 3.8935 MAE on 50,496 paired keys, zero exclusions. Weekly wins the zero-weekly-lag cohort. Spread and concentrated GBT MAEs 3.4546 and 3.4849. Fallback increased MAE for both. | Kaushik · [GBT comparison and affected subsets](handoffs/demand-gbt.md#held-out-results) |
| January fare, Jan 25–31 | Plain route median **$2.988688** vs. linear **$6.084679** MAE on 691,246 trips. The API serves the January route-median export with overall-median fallback. | Tramy and Kaushik · [baseline](handoffs/fare-baseline.md), [linear](handoffs/fare-model.md), [export](handoffs/fare-serving.md) |
| Replacement fare comparison (completed, not deployed) | Validation on Feb 15–21 chose a minimum of 5 training trips per route-and-time bucket. On Feb 22–29 the rule lowered MAE from **$3.0572 to $2.9077** on 857,912 paired trips. CatBoost was stopped before test and has no result. | Tramy · [completed replacement](handoffs/fare-time-median.md), [CatBoost stop](handoffs/fare-catboost.md) |
| Local integration | Combined API and two dashboards, plus isolated Kafka replay. The replay assembled 455/580/606, scored 497.4421129094179, showed weekly fallback 606 and actual 533, then restored 179 arrivals without revising the forecast. | Kaushik, Tramy and Tim · [API](handoffs/combined-api.md), [replay](worklogs/january-kafka-replay.md), [publication checks](worklogs/teammate-publication.md) |
| MLflow | Four imported January runs: weekly and linear demand, route median and linear fare. Experiments were imported from saved reports after training. | Kaushik · [MLflow import](handoffs/mlflow.md) |

MAE units are pickups per zone-hour for demand and USD per trip for fare. Each comparison uses its own paired held-out set. The February replacements use a later test window and different training data than the January serving artifacts.

## Design choices

| Choice | Detail | Where |
|---|---|---|
| Preserve every source trip | Invalid rows are quarantined with reasons; no deduplication | [Validation](VALIDATION.md) |
| Source clock kept as `timestamp_ntz` | No timezone conversion; New York time and DST are unverified | [Contracts](CONTRACTS.md#january-hourly-demand-targets-v1) |
| Covered zero is not missing | A covered hour without pickups counts zero; unknown coverage stays null | [Contracts](CONTRACTS.md#january-hourly-demand-targets-v1) |
| Final chronological split | Train all of 2023 (demand rows from 2023-01-08), validate January 2024, test February 2024 | [Final results §2](FINAL_RESULTS.md#2-split) |
| Earlier chronological splits | January: train Jan 1–21 (model fit Jan 8–21), validate Jan 22–24, test Jan 25–31. February: train Jan 1–Feb 14, validate Feb 15–21, test Feb 22–29 | handoffs below |
| Matched delays | Spread and concentrated withhold equal volumes each hour; only the previous hour is delayed | [pilot contract](CONTRACTS.md#january-batch-delay-simulation-v1) |
| Final serving choice | Demand linear regression and 2023 route median: lowest validation MAE, and also lowest on test | [Final results §5](FINAL_RESULTS.md#5-model-selection-check) |
| Earlier serving defaults | Weekly demand and plain January route median are served because they beat the January models on the test week | [demand](handoffs/demand-model.md#results), [fare](handoffs/fare-model.md) |
| Pinned artifacts | Jobs and the API accept only checksum-matched inputs and publish immutable batches | [Runbook](RUNBOOK.md#verified-artifact-bundle) |
| Requested fare time | Accepted by the API but has no effect on the served estimate | [consumer defaults](CONTRACTS.md#verified-local-consumer-defaults) |

## Key commands

Final demo, from the repository root with `artifacts/fullspan-2023/` in place. Exact commands and venv setup are in the [Runbook](RUNBOOK.md#full-span-models-final):

```bash
PYTHONPATH=src .venv/bin/python -m taxi_intelligence.serving.fullspan_app
TAXI_FULLSPAN_API_BASE_URL=http://127.0.0.1:8010 PYTHONPATH=src .venv-ui/bin/python \
  -m streamlit run src/taxi_intelligence/dashboard/fullspan_app.py --server.port 8503 --server.address 127.0.0.1
```

Earlier January demo: full setup, tests and the demo are in the [Runbook](RUNBOOK.md#teammate-demo-and-reproduction). The shortest path, with the bundle in place, from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.api.lock
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m taxi_intelligence.serving.app
```

Then `http://127.0.0.1:8000/docs`. Component rerun commands: [demand baseline](handoffs/demand-baseline.md#commands), [demand model](handoffs/demand-model.md#runtime-and-commands), [February GBT](handoffs/demand-gbt.md#commands), [route-and-time fare](handoffs/fare-time-median.md#rerun), [replay](worklogs/january-kafka-replay.md#commands), [MLflow](handoffs/mlflow.md#reproduction-commands).

## Artifact lineage

### Final run (14 months)

All Git-ignored. A checksummed demo ZIP from the clean Docker rerun is available locally for teammate transfer. [Runbook](RUNBOOK.md#inputs-and-artifacts)

| Stage | Path | Built from | Record |
|---|---|---|---|
| Raw TLC files | `data/tlc/yellow/yellow_tripdata_2023-01..2024-02.parquet` (14 files, 736,054,543 bytes) | TLC CloudFront monthly files | [§1](FINAL_RESULTS.md#1-dataset) |
| Cleaned trips | `<data-root>/fullspan/clean_trips/` (by `source_month`, 390,466,634 bytes in the original run) | raw files and zone lookup | Regenerated in the clean Docker rerun. [§12](FINAL_RESULTS.md#12-reproduce) |
| Models, medians, predictions, report | `artifacts/fullspan-2023/` (`report.json` SHA-256 `6bce3d51…`) | cleaned trips | [§12](FINAL_RESULTS.md#12-reproduce) |
| Live-prediction weights | `artifacts/fullspan-2023/demand/live-model.json` | demand linear model, cleaned trips | [§12](FINAL_RESULTS.md#12-reproduce) |
| MLflow runs | local `mlflow.db`, `mlruns/` | `report.json` and model folders | [§9](FINAL_RESULTS.md#9-mlflow) |

### Earlier history (January/February 2024)

All artifacts are Git-ignored; the [bundle](RUNBOOK.md#verified-artifact-bundle) carries the pinned copies. Batch IDs are the identifying prefixes in each path.

| Stage | Batch | Built from | Handoff |
|---|---|---|---|
| Jan accepted trips | `processed/.../month=01/.../batch=8e64286012e892812aeae741` | TLC January file and zone lookup | [validation](worklogs/january-trip-validation.md) |
| Feb accepted trips | `processed/.../month=02/.../batch=524cf7ef7ead9693d266e5f4` | TLC February file and zone lookup | [February](worklogs/february-ingestion-validation-pilot.md) |
| Jan hourly grid | `demand/.../month=01/.../batch=9bc0ed5ba9b5a4ef22f127ad` | Jan accepted | [hourly](worklogs/january-demand-hourly.md) |
| Feb hourly grid | `demand/.../month=02/.../batch=667ad60f501f489dbae5a6c4` | Feb accepted | [GBT](handoffs/demand-gbt.md#hourly-verification) |
| Weekly demand baseline | `demand/baseline/.../batch=1bcc19788217afd23a681fad` | Jan hourly | [baseline](handoffs/demand-baseline.md) |
| Delay scenarios | `demand/delay-simulation/.../batch=d68438c84a988999363ebfa0` | Jan hourly | [simulator](worklogs/january-demand-delay-simulation.md) |
| Jan demand model | `artifacts/demand-model/.../batch=faf2bdb5258f3dfa4a37418d` | Jan hourly | [model](handoffs/demand-model.md) |
| Jan demand scores (served) | `demand/model-scores/.../batch=12e73454fb110b990a465052` | model, delays, weekly baseline | [model](handoffs/demand-model.md) |
| Feb GBT model and scores | `artifacts/demand-gbt/.../batch=806584f17e1cd8a46860733e`, `demand/gbt-scores/.../batch=7622d7c0340d6347816e6d49` | Jan and Feb hourly | [GBT](handoffs/demand-gbt.md) |
| Jan fare export (served) | `artifacts/fare-serving/january-2024/route-medians.json` | Jan accepted, Jan 1–21 training | [export](handoffs/fare-serving.md) |
| Feb fare rule and test | `artifacts/fare-time-median/.../rule-batch=a273d95583429a41b4404896`, `test-batch=ce6e4b24ad3cd10309b158bb` | Jan and Feb accepted | [route-and-time](handoffs/fare-time-median.md) |
| Replay | `data/replay/midtown-center/jan-2024-midtown-161-1900-v1` | delays, Jan model, scores | [replay](worklogs/january-kafka-replay.md) |

## Size and remaining work

**Final dataset:** 14 files, 736,054,543 bytes on disk. Uncompressed, they are 1,192,909,039 bytes as Parquet column chunks (the measure used below) or 6,371,884,792 bytes decoded in memory (the `report.json` measure). See [Final results §1](FINAL_RESULTS.md#1-dataset).

**Remaining work (final scope):** see [Status](STATUS.md#remaining-work-final-scope). Retraining and full-span replay are future work under [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models).

*Earlier size record and ownership notes (2026-12-02), kept as history:* the two original TLC Parquet files total **100,310,925 bytes** on disk. The footer-based sum of uncompressed column chunks is **158,338,390 bytes**. This measures Parquet-encoded column chunks before compression. The verified archive's size and checksum are in the [Runbook](RUNBOOK.md#verified-artifact-bundle). No broader backfill has been acquired or measured: any 2018–2025 or 2019–2025 expansion, and any 10 GB figure for it, is a projection. The [assignment guidelines](references/project-guidelines.pdf) use roughly 10 GB uncompressed as guidance and require a reproducible end-to-end analysis, demo, code, report and meaningful team collaboration.

- **Tim** owns wider source inventory, raw and accepted processing, Kafka integration, Docker and CI. Broader backfill and clock/DST interpretation remain unverified.
- **Kaushik** owns demand evaluation and scoring, combined API and MLflow. Align live scoring contracts with Tim and confirm the GBT on a fresh window before considering promotion.
- **Tramy** owns fare evaluation and dashboard. **Deployment of the route-and-time rule is pending:** the API still serves the January 1–21 plain route median. Confirm the result on March, export a new serving artifact, and change the API's handling of requested time (it currently has no effect) before adopting it.
- **Team** owns originality review, report, deck and review history. The accepted 12-month rolling windows, quarterly and manual retraining, candidate evaluation, promotion/reload and rollback remain design. No such lifecycle was verified. See [Contracts](CONTRACTS.md#retraining-and-model-lifecycle) and [Decisions](DECISIONS.md).

For changes, start with [AGENTS.md](../AGENTS.md), [Project](PROJECT.md), [Architecture](ARCHITECTURE.md), [Contracts](CONTRACTS.md), [Status](STATUS.md), and the linked dated worklogs. [Runbook](RUNBOOK.md) owns setup, exact commands and fallbacks.
