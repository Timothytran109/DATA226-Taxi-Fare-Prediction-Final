# DATA 226 teammate start here

**Use the [local demo and fresh-checkout runbook](RUNBOOK.md#teammate-demo-and-reproduction).** This page is the index for teammates and future agents. The dated handoffs and worklogs carry full-precision metrics and command logs. Verified work is on branch `tim/data-profiling`, not `main`.

## Research question

How well can reproducible, forecast-time estimates of recorded Yellow Taxi pickups and pre-trip metered fares improve on simple chronological baselines? For demand, compare equal-volume spread and concentrated simulated delays to test whether the location of missing recent history changes the forecast error. Observed pickups measure recorded activity. TLC provides no arrival timestamps, so the delay experiment varies availability synthetically.

## What teammates can show

One combined FastAPI app serves saved January weekly demand forecasts with actuals and simulated comparisons, and January plain route-median fares. Fare uses pickup and drop-off geography. Requested time is accepted and currently has no effect. The two Streamlit pages call this API. The isolated Midtown Center Kafka/Spark replay scores a frozen January model in a separate process. The dashboard does not consume its stream. The February GBT and route-and-time fare rule are offline experiments.

## Verified research record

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
| Chronological splits | January: train Jan 1–21 (model fit Jan 8–21), validate Jan 22–24, test Jan 25–31. February: train Jan 1–Feb 14, validate Feb 15–21, test Feb 22–29 | handoffs below |
| Matched delays | Spread and concentrated withhold equal volumes each hour; only the previous hour is delayed | [pilot contract](CONTRACTS.md#january-batch-delay-simulation-v1) |
| Serving defaults chosen by evidence | Weekly demand and plain January route median are served because they beat the January models on the test week | [demand](handoffs/demand-model.md#results), [fare](handoffs/fare-model.md) |
| Pinned artifacts | Jobs and the API accept only checksum-matched inputs and publish immutable batches | [Runbook](RUNBOOK.md#verified-artifact-bundle) |
| Requested fare time | Accepted by the API but has no effect on the served estimate | [consumer defaults](CONTRACTS.md#verified-local-consumer-defaults) |

## Key commands

Full setup, tests and the demo are in the [Runbook](RUNBOOK.md#teammate-demo-and-reproduction). The shortest path, with the bundle in place, from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements.api.lock
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m taxi_intelligence.serving.app
```

Then `http://127.0.0.1:8000/docs`. Component rerun commands: [demand baseline](handoffs/demand-baseline.md#commands), [demand model](handoffs/demand-model.md#runtime-and-commands), [February GBT](handoffs/demand-gbt.md#commands), [route-and-time fare](handoffs/fare-time-median.md#rerun), [replay](worklogs/january-kafka-replay.md#commands), [MLflow](handoffs/mlflow.md#reproduction-commands).

## Artifact lineage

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

The two original TLC Parquet files total **100,310,925 bytes** on disk. The footer-based sum of uncompressed column chunks is **158,338,390 bytes**. This measures Parquet-encoded column chunks before compression. The verified archive's size and checksum are in the [Runbook](RUNBOOK.md#verified-artifact-bundle). No broader backfill has been acquired or measured: any 2018–2025 or 2019–2025 expansion, and any 10 GB figure for it, is a projection. The [assignment guidelines](references/project-guidelines.pdf) use roughly 10 GB uncompressed as guidance and require a reproducible end-to-end analysis, demo, code, report and meaningful team collaboration.

- **Tim** owns wider source inventory, raw and accepted processing, Kafka integration, Docker and CI. Broader backfill and clock/DST interpretation remain unverified.
- **Kaushik** owns demand evaluation and scoring, combined API and MLflow. Align live scoring contracts with Tim and confirm the GBT on a fresh window before considering promotion.
- **Tramy** owns fare evaluation and dashboard. **Deployment of the route-and-time rule is pending:** the API still serves the January 1–21 plain route median. Confirm the result on March, export a new serving artifact, and change the API's handling of requested time (it currently has no effect) before adopting it.
- **Team** owns originality review, report, deck and review history. The accepted 12-month rolling windows, quarterly and manual retraining, candidate evaluation, promotion/reload and rollback remain design. No such lifecycle was verified. See [Contracts](CONTRACTS.md#retraining-and-model-lifecycle) and [Decisions](DECISIONS.md).

For changes, start with [AGENTS.md](../AGENTS.md), [Project](PROJECT.md), [Architecture](ARCHITECTURE.md), [Contracts](CONTRACTS.md), [Status](STATUS.md), and the linked dated worklogs. [Runbook](RUNBOOK.md) owns setup, exact commands and fallbacks.
