# Architecture

This is the accepted project direction from supplied context, not a deployed system. [Status](STATUS.md) records verified implementation. [Project](PROJECT.md) defines scope and ownership; [Contracts](CONTRACTS.md) defines boundaries.

The **verified final flow** is the full-span batch pipeline directly below ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)). Later sections keep the earlier January/February execution and the earlier target design. In that design, Kafka replay of the final models and the retraining lifecycle are future work.

## Verified final flow — full-span batch pipeline (2026-12-03)

```mermaid
flowchart LR
    TLC["14 TLC monthly Parquet files, 2023-01 to 2024-02"] --> CLEAN["Spark cleaning: accepted and quarantined with reasons"]
    CLEAN --> FROWS["Fare rows: geographic drop-off, fare > 0"]
    CLEAN --> GRID["Zone-hour grid, 263 zones: lags 1h/24h/168h, hour, day, 2023 zone-hour mean"]
    FROWS --> SPLIT["Chronological split: train 2023, validate Jan 2024, test Feb 2024"]
    GRID --> SPLIT
    SPLIT --> FML["Fare: 2023 route medians, linear regression"]
    SPLIT --> DML["Demand: weekly and previous-hour baselines, linear regression, GBT"]
    FML --> ART["artifacts/fullspan-2023: models, route medians, Jan-Feb predictions, report.json"]
    DML --> ART
    ART --> LIVE["export_live_demand: live-model.json"]
    ART --> MLF["MLflow: fare and demand runs"]
    ART --> API["FastAPI fullspan_app, port 8010"]
    LIVE --> API
    API --> UI["Streamlit: Demand forecast, Live prediction, Fare estimate, Model scorecard"]
    ART -.-> KAFKA["Future work: Kafka replay of the final models"]
    ART -.-> RETRAIN["Future work: scheduled/manual retraining"]
```

API routes in [`serving/fullspan_app.py`](../src/taxi_intelligence/serving/fullspan_app.py): `GET /health`, `GET /fullspan/summary`, `GET /fullspan/zones`, `GET /fullspan/demand/forecast`, `GET /fullspan/demand/day`, `GET /fullspan/demand/profile`, `GET /fullspan/demand/live` and `POST /fullspan/fare/estimate`. The forecast and day routes serve the saved Spark predictions. The live route recomputes the linear-regression forecast at request time from the exported weights, which reproduce the saved predictions ([Final results §12](FINAL_RESULTS.md#12-reproduce)). Dashed arrows are not implemented. Metrics, checks and limitations are in [Final results](FINAL_RESULTS.md).

## Earlier verified local execution (January/February 2024)

Verified acquisition and validation produce two monthly batches and hourly grids. Batch evaluation writes separate January and February artifacts. The combined FastAPI app reads the pinned saved January demand comparison and January plain route-median fare export, and the two Streamlit pages call it. The offline GBT and route-and-time rule remain separate. MLflow imports saved January reports.

```mermaid
flowchart LR
    TLC["TLC Jan and Feb 2024 files"] --> VAL["Spark validation: accepted and quarantine"]
    VAL --> HOUR["Zone-hour grids"]
    HOUR --> DEM["Baselines, delay scenarios, MLlib models"]
    VAL --> FARE["Fare medians and models"]
    DEM --> SAVED["Pinned January comparison"]
    FARE --> EXPORT["Pinned January route medians"]
    SAVED --> API["Combined FastAPI"]
    EXPORT --> API
    API --> UI["Two Streamlit pages"]
    DEM --> KAFKA["Isolated Kafka and Structured Streaming replay, one case"]
    DEM --> MLF["MLflow import of January reports"]
    FARE --> MLF
```

February GBT and the February route-and-time fare rule are offline outputs with no consumer.

Kafka and Spark Structured Streaming run the isolated Midtown Center pilot, with an explicit cutoff, restored late history and a frozen January model. It writes a replay-specific local forecast and report. Dashboard retrieval of live replay state is future work. See [Start Here](START_HERE.md) and the [verified Runbook](RUNBOOK.md#teammate-demo-and-reproduction).

## Earlier target system flow (design)

This is the earlier accepted design. Under [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models), the replay branch is only a January 2024 prototype and the lifecycle branch (schedule, Model Management, candidate activation) is future work. Neither is part of the delivered system.

```mermaid
flowchart LR
    TLC["NYC TLC historical trips"] --> B["Spark batch ingestion and cleaning"]
    B --> SPLIT["Chronological data separation"]
    SPLIT --> DATA["Complete validated historical snapshots"]
    DATA --> PLAN["Eligible training and evaluation plan"]
    SCHED["Three-month real-calendar schedule"] --> JOB["Job ID and status records"]
    MGMT["Model Management: authorized operators"] --> JOB
    JOB --> WORK["Separate worker: shared scheduled and manual pipeline"]
    PLAN --> WORK
    PLAN --> MGMT
    WORK --> TRAIN["From-scratch task training and earlier chronological tuning"]
    TRAIN --> ML["MLflow experiments and artifacts"]
    ML --> EVAL["Candidate and current: same later evaluation month"]
    CURRENT["Current task version continues serving"] --> EVAL
    EVAL --> MGMT
    EVAL --> GATE["Passing agreed checks and authorized manual activation"]
    MGMT --> GATE
    GATE --> LOAD["Per-task consumer reload verification and rollback"]
    ML --> LOAD
    JOB --> MGMT
    SPLIT --> HOLD["Reserved final project test and replay period"]
    HOLD --> K["Kafka replay producer and topics"]
    K --> SS["Spark Structured Streaming ingestion and aggregation"]
    SS --> FE["Demand feature preparation"]
    LOAD --> DM["Fixed active demand version and preprocessing"]
    DM --> SCORE["Demand inference at simulated forecast times"]
    FE --> SCORE
    SCORE --> OUT["Prediction outputs and retrieval boundary TBD"]
    OUT --> API["FastAPI"]
    LOAD --> FM["Independent active fare version and preprocessing"]
    USER["Interactive fare inputs"] --> FARE["Separate fare inference"]
    FM --> FARE
    FARE --> API
    API --> UI["Streamlit: Historical replay — live processing"]
    SS --> VIS["Replay progress and observed pickups"]
    VIS --> UI
    EVAL --> UI
```

Arrows show intended logical dependencies. Kafka and Spark Structured Streaming are committed components under [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming); other transport/retrieval details, persistence services, and model registry choices are not selected. Docker environments, pipeline integration, documented execution, and lightweight GitHub Actions checks are committed supporting deliverables. No runtime implementation is implied.

The lifecycle branch is accepted under [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). Worker, schedule, job-record and reload boxes describe responsibilities, not selected infrastructure. Each task has independent active/candidate versions. Artifact availability alone cannot activate a model: the checks/manual-control gate and actual consumer loading are required.

## Components and storage layers

| Layer | Planned responsibility | Contract boundary |
|---|---|---|
| Acquisition | Select files, download, validate integrity/coverage, preserve provenance | Source manifest and raw data |
| Raw | Retain unchanged source files and supporting lookup/version evidence | Source-to-cleaning input |
| Spark processing | Normalize schema; apply agreed quality rules; reconcile retained/excluded rows | Cleaned trip dataset |
| Derived data | Build zone-hour aggregation, demand lags, common and fare-specific features | Task feature/target datasets |
| Training/evaluation | Chronological splits, training-only fitted preprocessing, baselines and MLlib models | Metrics, fitted transformations, model artifacts |
| Experiment/artifact tracking | Link data, code, configuration, parameters, metrics, and artifacts with MLflow | Reproducible experiment and retrieval references |
| Candidate execution/management | Shared scheduled/manual pipeline outside request handling; independent task jobs and versions, comparison/check results, gated manual activation and rollback | Authoritative lifecycle contract; worker/scheduler/persistence/authorization TBD |
| Replay | Emit held-out historical events under an agreed simulated clock and availability policy | Kafka event, ordering, identity, and reset contracts |
| Streaming | Ingest replayed events, aggregate observed pickups, prepare information for updated demand features | Tim/Kaushik aggregation-to-scoring contract |
| Demand scoring | Apply fixed demand model and fitted preprocessing to updated features at agreed issue times | Prediction identity, target interval, issue time, and retrieval contract |
| Serving | Expose demand outputs and separate interactive fare inference through FastAPI | API and model handoff contracts |
| UI | Refresh replay progress, observed counts, forecasts, actual comparisons, evaluation, and limitations | Refresh/retrieval contracts; label: Historical replay — live processing |

These are logical storage layers. Except for the initial raw/mount decisions below, physical paths, file formats, partitioning, retention, and write modes remain TBD. Local `data/` and `artifacts/` directories are scaffolded; see their [data](../data/README.md) and [artifact](../artifacts/README.md) guidance. No database or shared object storage is assumed.

Initial implementation exception: [D-008](DECISIONS.md#d-008--initial-raw-storage-and-pipeline-environment) selects raw `data/raw/yellow/year=YYYY/month=MM/` and versioned manifests outside generated data. A single Compose `pipeline` container installs the package and runs synthetic checks with local Spark; it binds local data/artifacts only. This is each teammate's local storage, not shared storage. Other layers and committed Kafka/retraining/services remain future work. [Runbook](RUNBOOK.md#initial-pipeline-container) owns runtime versions, permissions and commands.

## Batch foundation and training

Batch historical processing and two training tasks are accepted. Each training run must identify input coverage, features, split policy, preprocessing, parameters, evaluation, code, and environment. The chosen artifact must include or identify the fitted transformations needed to keep inference consistent.

Use the accepted [training/evaluation window policy](CONTRACTS.md#coverage-and-chronological-separation). Candidate training and earlier tuning are separated from the subsequent incumbent-comparison month. Reserve a distinct final project test/replay period outside repeated candidate selection, training and tuning. Exact date allocations, eligible coverage and initialization history remain TBD. Held-out future records or their derived aggregates must not become features earlier in simulated time.

## Candidate execution and activation

The authoritative [lifecycle contract](CONTRACTS.md#retraining-and-model-lifecycle) defines coverage and controls. A three-month real-calendar schedule and the Model Management **Train candidate** control request the same pipeline. The UI shows planned dates before submission, returns a job ID promptly, and exposes job/comparison state; a separate worker/process performs training/evaluation. The current model continues serving. Same-model concurrent jobs are prevented; dispatch, persistence, scheduler and authorization technology remain undecided.

Demand and fare candidates/active versions are independent. Compare each candidate to its current task version on the same later data unused in either model's training. Agreed checks gate eligibility; numerical thresholds and zone-level regression limits remain TBD, and aggregate error improvement is insufficient. Authorized manual **Activate candidate** must cause running serving/scoring consumers to load the selected version/preprocessing and verify the reload. An MLflow alias change alone proves no reload. Preserve prediction version attribution and previous versions for rollback. Concrete switching, recovery and confirmation mechanisms remain TBD.

## Replay, aggregation, and fixed-model inference

Replay is historical data processed as events, not an external live feed. A producer publishes held-out trip events through Kafka according to a simulated clock; Spark Structured Streaming ingests them, aggregates observed pickups, and prepares updates for demand features. Replay clock/speed/order, event availability, event-time policy, window completion, and lag initialization remain [unresolved contracts](CONTRACTS.md#historical-replay-and-streaming-contracts).

Replay events update features and invoke the fixed active demand model/preprocessing at defined simulated forecast issue times; retraining is a separate execution path. New events neither fit a model nor implicitly activate a candidate. How deliberate operator activation coordinates with an ongoing replay remains TBD under the lifecycle contract; record the actual model version on every prediction. Define issue times and available lag information before scoring. Historical files may contain completed-trip fields, but replay must not reveal those fields before their simulated availability. Pickup forecasting must not require post-trip fields at pickup time.

Timothy owns streaming ingestion/aggregation, and Kaushik owns demand feature definitions and model scoring consistency; they jointly define the aggregation-to-scoring contract. Updated inputs trigger scoring, but a model may return the same numerical prediction after an update. Do not promise exactly-once end-to-end behavior without a design covering replay identity, processing, recovery, and output writes.

## Serving, dashboard, and separate fare prediction

Demand outputs flow through an unresolved prediction storage/retrieval boundary to FastAPI and Streamlit. The architecture commits to streaming-driven inference; persistence choice, scoring location/trigger mechanism, API routes/payloads/errors, model loading, and dashboard refresh mechanics remain TBD. Spark MLlib serving may require a Spark runtime or another validated compatibility approach; no runtime conversion is selected here.

Interactive fare prediction remains a separate path using its trained fare model and agreed request inputs. It does not require replay-triggered fare scoring. Fare target and prediction-time feature availability still need agreement.

The future live replay view will use **Historical replay — live processing** and visualize replay progress, observed pickups, demand forecasts, and evaluation alongside the fare interaction. Compare forecasts with actual pickups only for matching target hours under the agreed completeness/late-event policy. Retrieval of progress/counts/evaluation and refresh behavior remain TBD. [Proposed demo criteria](PROJECT.md#proposed-demo-acceptance-criteria--pending-team-review) await team review.

The separate **Model Management** page offers demand/fare selection, planned dates, training job status/results, active/candidate versions and authorized training/activation controls as defined in [Contracts](CONTRACTS.md#model-management-and-execution-boundaries). Retraining may be demonstrated separately. Any proposed reduced-data training demo must be clearly labelled and must not silently replace the full evaluation model; a simulated schedule must also be labelled separately from real-calendar cadence.

## Execution and open design choices

| Accepted direction | Still unresolved |
|---|---|
| Deterministic documented pipelines | Entry points, dependency ordering, configuration mechanism, orchestrator if any |
| Docker for reproducibility | Image/runtime versions, container topology, use of Compose |
| MLflow for tracking | Local/shared deployment, backend/artifact access, retrieval; registry service not assumed |
| Lightweight GitHub Actions checks | Check selection and environment |
| Historical source development on a small subset | Exact files, period, lookup version, eventual scale |
| Kafka historical replay and Spark Structured Streaming | Event/topic/key/identity, time and availability semantics, watermarks/late events, reset/checkpoints/recovery |
| Fixed demand inference from updated features | Aggregation-to-scoring interface, lag context, issue times, output storage/retrieval and refresh |
| Independent candidate lifecycle and manual activation | Worker/scheduler/authorization/persistence, calendar anchor, numerical/zone checks, atomicity/recovery and load confirmation |

Implement batch foundations and evaluated models first, then replay/streaming integration, then verify the complete API/UI demonstration. This ordering does not reduce the committed scope.

*Update 2026-12-03 ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)):* the small-subset row is resolved (final period 2023-01 to 2024-02). The Kafka, fixed-inference-from-replay and candidate-lifecycle rows are future work, not open commitments. GitHub Actions checks are not implemented.

Approve consequential choices through [Decisions](DECISIONS.md), update contracts, and add verified operations to the [runbook](RUNBOOK.md). The compact diagram is a starting point for the report; detailed accepted table structures are still pending contract work.

## Initial acquisition implementation - 2026-12-01

The source acquisition layer now has a manifest-driven one-file CLI, streamed temporary downloads, Parquet metadata/hash validation, ignored receipts and verified reuse. Only the required source manifest is embedded in the pipeline image. This extends the initial environment scope; other processing/model/streaming/service components remain pending. See [Ingestion](INGESTION.md) for contracts and [Status](STATUS.md) for runtime evidence. Read-only Spark inspection does not implement cleaning or temporal feature semantics.

## January validation implementation

After verified acquisition, the versioned [pickup eligibility contract](VALIDATION.md) joins only a unique official zone lookup, then routes every source occurrence to accepted/quarantine while preserving original fields. Quality flags are separate from eligibility. Readback validates schema, reasons and original-field multisets; a batch-identified immutable publication contains both datasets and a compact report. No hourly features/models are created. See [Runbook](RUNBOOK.md#january-trip-validation-and-processing) and [Status](STATUS.md) for commands/evidence. Raw NTZ values remain unchanged; New York local time is proposed, requiring verification before broader processing.
