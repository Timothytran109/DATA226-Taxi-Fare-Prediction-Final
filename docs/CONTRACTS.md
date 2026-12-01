# Dataset and service contracts

This is the authoritative place for producer/consumer agreements. **Agreed** means supported by supplied project context or an accepted decision. **Proposed** is review material only. **TBD** is unresolved and must be settled before dependent implementation. No complete schema or API interface has been approved. The names below identify logical datasets, not committed table names or fields.

For every accepted contract record: identifier/version, status, producer, consumers, grain, fields/types/nullability/constraints, units, time semantics, source coverage, availability, validation, write/rerun behavior, and related decision. Record breaking changes and migration expectations here and link the [decision](DECISIONS.md). Owners coordinate before consumers adopt changes; task worklogs record progress.

## Agreement register

| Boundary | Agreed | Producer → consumers | Open before implementation |
|---|---|---|---|
| Source/manifest | Yellow Taxi January 2024 manifest/receipt v1; raw inputs unchanged; small subset first | Tim → processing and both task owners | Broader files/period, lookup version, dataset quality/coverage rules |
| Cleaned trips/common features | Spark cleaning and schema normalization | Tim → Kaushik and Tramy | Field mapping, types, quality rules, time semantics, common feature definitions |
| Demand dataset | Zone-hour aggregation for next-hour pickup count prediction | Kaushik → demand training/serving | Time grid, coverage/zero rules, target interval, lags, issue time |
| Fare dataset | Trip-level fare estimation | Tramy → fare training/serving | Fare definition, prediction time, available features, exclusions |
| Historical replay | Held-out chronological historical trip events through Kafka | Tim → Spark streaming ingestion | Event schema/topic/key/identity, clock/speed/order, simulated availability and reset |
| Streaming aggregation → scoring | Spark Structured Streaming updates feed fixed-model demand inference | Tim → Kaushik; contract jointly defined | Event-time/window/lag semantics, interface, triggers, checkpoint/recovery and duplicate policy |
| Model handoff | Spark MLlib models; MLflow tracking; independent task versions and gated manual activation | Task model owners → Kaushik (serving), Tramy (UI/results) | Artifact structure, retrieval, preprocessing/runtime and verified reload mechanisms; numerical checks |
| Candidate lifecycle | Independent demand/fare versions; scheduled/manual shared pipeline; gated manual activation and rollback | Model owners → execution/serving/UI consumers | Concrete job, worker, scheduler, persistence, authorization and reload mechanisms; numerical checks |
| API/UI | FastAPI demand outputs and separate fare prediction; Streamlit replay/prediction/evaluation views | Kaushik → Tramy; Tim supplies replay/observed-count information | Prediction storage/retrieval, routes, payloads, errors, evaluation access and refresh |

Ownership details remain in [Project](PROJECT.md).

## Source manifest and coverage

**Status:** manifest required; versioned manifests belong in [configs/source-manifests/](../configs/source-manifests/README.md), separate from ignored generated data. Initial manifest version 1 now selects one January 2024 file; see [Ingestion contract](INGESTION.md) for implemented acquisition/receipt fields and policies. Broader dataset contracts, cleaning and prediction targets remain TBD.

Initial raw storage is `data/raw/yellow/year=YYYY/month=MM/` (no spaces around `=`); ingestion must create directories automatically and preserve raw bytes. Directory existence is not downloaded/validated coverage. The [Yellow Taxi dictionary](references/data_dictionary_trip_records_yellow.pdf) defines source field meanings, not observed per-file fields/types or accepted cleaning/target rules. Inspect each source schema and record differences. Download metadata/local hashes support provenance/change detection, not authenticity without independent trusted verification. No source authenticity guarantee is currently established.

| Information to specify | Type/constraint decision still required |
|---|---|
| Source identity and provenance | URL/reference, selected period, acquisition time, source version if available |
| Integrity and size | Checksum algorithm/value, bytes, validation result; record measurements rather than estimates |
| Coverage | Expected versus acquired files/periods, partial/missing/invalid files and disposition |
| Schema and lookup evidence | Observed schema/version, relevant taxi-zone lookup/version, normalization mapping |
| Local reference | Resolvable raw file location under the eventual storage convention |

Beyond the implemented one-file acquisition contract, broader manifest/coverage requirements remain TBD. The initial 2019–2025 suggestion does not establish source coverage. Missing coverage must remain distinguishable from zero observations downstream.

## Cleaned trips and common features

**Agreed grain:** a retained source trip record after documented quality decisions. There is no agreed reliable natural trip primary key. Do not blindly deduplicate identical-looking trips; document evidence and approval before deduplication. Any technical lineage identifier would need its own generation and rerun contract.

| Logical content to define | Fields/types/constraints status |
|---|---|
| Trip time information | Source mapping, timestamp types, timezone, daylight-saving handling, null/invalid/range policy TBD |
| Taxi-zone references | Pickup/drop-off mappings as needed, ID types, valid lookup domain, unknown-zone behavior TBD |
| Trip and fare measurements | Included source columns, units, numeric types, nullability, valid ranges and exclusion policy TBD |
| Common features | Names, formulas, types, availability time, and consumers TBD |
| Lineage and quality | Source linkage, rejection reasons, reconciliation counts, retention format TBD |

Before acceptance: establish input/output row reconciliation, schema drift policy, join uniqueness/cardinality, unmatched-zone handling, and output write/rerun behavior. Detailed field-level table structures for the report must come from accepted mappings, not this planning checklist.

## Demand features and target

**Agreed:** aggregate observed pickups by taxi zone/hour and predict next-hour pickup counts. These counts are not unmet demand or available supply.

- Grain: zone-hour; which timestamp represents the target/feature interval and how it is encoded remain TBD.
- Fields/types/constraints: zone identifier, interval identity, count, coverage indicator, calendar/lag/rolling features are conceptual needs only; exact names, types, nullability, uniqueness, count bounds, and keys TBD.
- Temporal contract: select timezone; define repeated/skipped daylight-saving hours; define interval boundaries, forecast issue time, target hour, source latency/cutoff, and which lag history is available then.
- Coverage: define the expected zone-hour grid, valid zero-pickup cells, missing/partial source coverage, and incomplete interval handling. Do not fill unknown coverage with zero.
- Leakage: no target/future hour may enter lag/rolling features. Chronological split dates, window-boundary handling, baseline(s), metric definitions, and test policy TBD.
- Serving: updated features from replayed events trigger inference with the fixed trained demand model at agreed simulated issue times. Feature-history access, scoring placement/trigger interface, and prediction retrieval remain TBD. Historical replay is the source; no external live feed is assumed.

## Historical replay and streaming contracts

**Agreed:** Kafka historical replay and Spark Structured Streaming are committed deliverables under [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming). Replay events update features and invoke the fixed active demand model; they do not retrain it. Scheduled/manual candidate retraining is a separate lifecycle under [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). Timothy and Kaushik jointly define the aggregation-to-scoring contract, with each responsible for their own component's correctness.

All implementation choices below are **TBD**, not approved examples or defaults:

| Decision boundary | Agreement needed before dependent implementation |
|---|---|
| Kafka event schema, topic, key, event identity | Fields/types/nullability/units, schema version, routing/key semantics, and repeatable event identity. Do not invent a natural trip primary key. |
| Timestamp semantics, timezone, daylight-saving treatment | Distinguish source timestamp, event time, simulated availability/issue time, and wall-clock processing time; specify timezone and repeated/skipped hours. |
| Replay clock, speed, ordering | Clock origin/progression, pacing, ordering guarantees and bounds, and relation between simulated and wall time. |
| Field availability at simulated time | Define when each field becomes visible. Do not expose future information or require post-trip distance, duration, fare, or other completed-trip fields at pickup time for pickup forecasting. |
| Event time, watermarks, late-event policy | Event-time column, watermark semantics/threshold if used, late/out-of-order treatment, dropped/corrected counts, and observability. No threshold selected. |
| Window completion and forecast issue time | Interval boundaries, completion criteria, inference schedule, history cutoff, partial windows, and corrections after issue time. |
| Initial lag-feature history | Permitted pre-replay context and coverage, warm-up, missing lags, and proof that context was available before each issue time; no future held-out aggregate may seed earlier features. |
| Duplicates and replay/reset behavior | Distinguish legitimate identical-looking trips from delivery duplicates; define identity, duplicate disposition, replay/run separation, offsets/state/output reset, and reproducible comparisons. |
| Checkpoint and recovery | Checkpoint location/ownership/lifecycle, restart behavior, offset/state compatibility, interrupted scoring/writes, and recovery verification. |
| Aggregation-to-scoring interface | Grain, fields/types/order, coverage/completeness, lag/feature responsibility, delivery boundary, trigger, versioning, validation, and errors; Tim and Kaushik jointly approve. |
| Prediction storage and API retrieval | Storage mechanism/location if needed, prediction/run/model identity, issue/target-hour semantics, updates/revisions, freshness/completeness, retrieval payloads/errors; no database selected. |
| Dashboard refresh | Retrieval path, refresh cadence/trigger, replay progress and count display, loading/stale/reset states, consistent run/target-hour comparisons. Use the accepted label **Historical replay — live processing**. |

No end-to-end exactly-once guarantee is accepted. Such a claim requires a design and evidence across producer identity/replays, Kafka, streaming state/checkpoints, scoring, output writes, and API retrieval. Keep raw inputs unchanged and specify repeatable output behavior independently of transport guarantees.

Training/inference transformations must remain consistent. Updated inputs trigger scoring; numerical outputs need not change for every update. Actual pickups used for evaluation must match each forecast's target hour and must not enter features before issue time. Detailed [demo criteria](PROJECT.md#proposed-demo-acceptance-criteria--pending-team-review) remain proposed pending team review.

## Fare features and target

**Agreed grain:** trip-level prediction. **TBD:** whether the target means base fare or another amount, its currency/unit/type, exclusions, null/range policy, and prediction moment.

Candidate feature categories for review include zone/time information and trip characteristics available at the agreed prediction moment; these are illustrative, unapproved examples, not a feature list. Actual post-trip distance is not automatically available pre-trip. Its use requires an explicit scenario and availability contract; the same review applies to duration and other post-trip measurements.

Before acceptance: define feature names/types/order, required versus optional inputs, missing/unseen category behavior, units, source mappings, target leakage exclusions, chronological splits, preprocessing fit boundaries, baselines, and metrics. Keep training and inference transformations consistent.

## API requests and responses

**Status:** FastAPI accepted; routes, methods, payload fields, types, and schemas all TBD. No runnable examples or approved endpoint names exist yet.

| Contract section | Required agreement |
|---|---|
| Prediction request | Task identification, accepted input fields/types/units, required values, bounds, time semantics, feature availability, single/batch behavior |
| Prediction response | Prediction meaning/unit, target interval where relevant, model/version identity, data coverage/freshness if relevant, uncertainty only if supported |
| Validation and failures | Missing/invalid inputs, unseen zones/categories, unavailable model/history, error structure and HTTP behavior |
| Operational expectations | Model readiness/load failures, supported runtime, latency/concurrency scope appropriate to the demo |
| UI/evaluation access | Displayed metrics/splits, result retrieval format, limits, and fallback behavior |
| Replay demand retrieval | Prediction/run/model identity, forecast issue and matching target hour, freshness, completeness, and reset/revision behavior |
| Separate fare interaction | Agreed fare inputs, prediction moment, target/unit and validation independent of replay demand scoring |

No service contract is accepted until the serving owner and consumers review it and evidence is linked.

## Model and evaluation handoff

Each model owner must supply the agreed retrieval location or MLflow run/artifact reference, code revision, configuration, data/coverage identity, feature contract/version, fitted preprocessing, feature order/types, target/unit, split boundaries, baseline and model metrics, environment/runtime compatibility, loading procedure, and known limitations.

Concrete artifact layouts, serialization/version choices and retrieval/storage mechanisms remain TBD. Model selection/activation behavior is accepted below; numerical checks and implementation mechanisms remain unresolved. Do not assume a registry service. Verify loading and a small prediction example against training behavior before serving integration. Record actual results in the task worklog and accepted operational commands in [Runbook](RUNBOOK.md).

## Retraining and model lifecycle

**Status: accepted design, unimplemented**, under [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). This section is authoritative for retraining behavior; field names, payload schemas, infrastructure and numerical thresholds are not finalized.

### Independent models and requests

- Demand and fare models have independent versions and independent activation. Training or activating one does not implicitly train or activate the other.
- Request retraining every three months on real calendar time. Schedule anchor, timezone, missed-run behavior and implementation remain TBD. A separately labelled historical simulation may demonstrate a simulated schedule; replay time does not silently advance the real schedule.
- Authorized operators can request manual retraining using **Train candidate**. Scheduled and manual requests use the same training pipeline and eligibility/evaluation rules.
- Show planned training/evaluation dates before submission. Derive dates from complete, validated historical coverage and its snapshot/manifest, not simply today's date. Revalidation at execution must not silently change the displayed plan; plan/confirmation semantics remain TBD.
- **Train candidate** returns a job ID promptly; execution runs in a separate worker/process, not a long dashboard or API request. No concrete latency target is selected.
- Prevent duplicate concurrent training jobs for the same model across scheduled and manual requests. Cross-model concurrency, locking/idempotency, job persistence, dispatch and recovery mechanisms remain TBD.

### Coverage and chronological separation

At a retraining checkpoint, the default plan is:

| Role | Accepted coverage |
|---|---|
| Evaluation | Latest complete, validated historical month |
| Training | The 12 complete months immediately preceding that evaluation month, as a rolling contiguous window |
| Tuning/validation | Earlier chronological validation within the training window; never the final evaluation month |
| Final project test/replay | Separately reserved chronological period, not repeatedly used to choose candidates |

Train each candidate **from scratch**; do not incrementally fit the active model. Fit learned preprocessing only on training data, within chronological tuning boundaries as appropriate, and preserve the fitted transformations with the candidate. The final evaluation month is outside training and later than the training window.

Use complete, validated historical data with recorded coverage. If the 12-month training window or subsequent evaluation month is not eligible, report the specific reason and do not silently shorten the window. Exact completeness/validation criteria, month/timezone boundaries, coverage cutoffs and date allocations remain TBD. Do not invent dates or sizes.

Compare candidate and current model on **the same later evaluation data that neither used for training**. Verify both models' coverage/lineage; earlier tuning must not consume the final evaluation month. If lineage cannot establish a clean comparison or reserved final test/replay data conflict with the default plan, report the conflict rather than reuse protected data or claim a valid comparison. The reserved final period must remain outside repeated candidate selection, training and tuning; exact allocation is TBD. Any alternative coverage plan requires explicit agreement and disclosure.

### Evaluation, acceptance, activation and rollback

- The current model continues serving predictions during candidate training/evaluation; producing a candidate does not activate it.
- Show candidate/current comparison results and whether each agreed acceptance check passed. A completed job is not proof that the candidate passed checks or became active.
- Numerical thresholds and zone-level regression limits remain **TBD**. A lower overall error alone is insufficient; do not invent passing thresholds or declare a candidate eligible before checks are agreed and verified. Metric definitions, zone-level coverage/regression checks, and failure/missing-result handling need agreement.
- Only candidates passing the agreed checks are eligible for manual **Activate candidate** by authorized operators. No automatic activation follows a schedule, completed job, or improved metric.
- Activation must explicitly cause relevant serving/scoring components to load the selected task/model version and its preprocessing, with reload verification. An MLflow alias change alone is not proof that running components reloaded. Version-switch coordination, in-flight predictions, partial reload failure behavior and confirmation mechanisms remain TBD; do not report successful activation without evidence of the selected version being loaded.
- Preserve model-version attribution on predictions, including after activation and rollback. Keep previous versions available for rollback; retention, operator rollback interface and reload/recovery mechanics remain TBD. Rollback must restore the selected version in running consumers, not only a metadata pointer.

### MLflow attempts and job records

Record every attempt, including failures. These are required logical record contents, not approved field names/types or a choice of persistence technology:

| Required content | Meaning |
|---|---|
| Model/task and trigger | Demand or fare; scheduled or manual; job ID and associated run references when available |
| Training and evaluation coverage | Planned and actual month ranges, validation eligibility/disposition, and incumbent/candidate comparison coverage |
| Data identity | Snapshot or manifest identifier and coverage evidence |
| Code/configuration | Code revision and configuration used |
| Successful training outputs | Parameters, metrics, fitted preprocessing and model artifacts actually produced |
| Outcome | Queued/running/evaluating/completed/failed status, failure details and acceptance-check results |
| Model identity/activation evidence | Candidate/current versions, selected activation/rollback version and actual consumer reload evidence |

Track attempts and experiment/artifact lineage through MLflow and job records; how those records are persisted/linked remains TBD. Never fabricate an artifact for a failed training run. Reference only artifacts actually produced; if none exist, record that fact and the failure. Preserve status and failure evidence even when training or evaluation cannot complete.

### Model Management and execution boundaries

Provide a **Model Management** dashboard page with demand/fare model selection, planned training/evaluation dates before submission, **Train candidate**, job ID, queued/running/evaluating/completed/failed status, comparison/check results, active version, candidate version and gated **Activate candidate**. Limit training and activation controls to authorized operators; enforcement must cover the execution boundary as well as the UI, with its authorization mechanism TBD.

Historical replay remains separate: new events update features and invoke the fixed active model; retraining can be demonstrated independently. No replay event triggers model fitting or implicit activation. Explicit operator activation/reload is the only accepted version-change path. How a deliberate version switch interacts with a running reproducible replay remains an open coordination decision; prediction attribution must remain intact.

A reduced-data demo training mode may be proposed but is **not accepted as a replacement** for the full evaluation model. It must be clearly labelled, disclose its coverage/limitations and never silently replace the full evaluation model. Do not treat development-on-a-subset guidance as permission to shorten the accepted retraining window.

Remaining design decisions: worker/process and dispatch; scheduler and calendar anchor/timezone; job/MLflow/prediction persistence and API schemas; authorization; same-model concurrency and recovery; coverage eligibility and reserved periods; checks/thresholds/zone-level regression limits; activation/reload confirmation and rollback coordination; dashboard polling/refresh; infrastructure ownership. No new service, database, registry, queue or orchestration product is selected here.
