# Dataset and service contracts

This is the authoritative place for producer/consumer agreements. **Agreed** means supported by supplied project context or an accepted decision. **Proposed** is review material only. **TBD** is unresolved and must be settled before dependent implementation. No complete schema or API interface has been approved. The names below identify logical datasets, not committed table names or fields.

For every accepted contract record: identifier/version, status, producer, consumers, grain, fields/types/nullability/constraints, units, time semantics, source coverage, availability, validation, write/rerun behavior, and related decision. Record breaking changes and migration expectations here and link the [decision](DECISIONS.md). Owners coordinate before consumers adopt changes; task worklogs record progress.

## Agreement register

**Scope update, 2026-12-03 ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)).** The final project is the 14-month batch run (train 2023, validate January 2024, test February 2024), recorded in [Final results](FINAL_RESULTS.md). The source, cleaned-trip, demand and fare rows below still describe the January 2024 pilot contracts; the final run reads and cleans the 14 monthly files in `fullspan_train.py` and has no separately approved contract. The historical replay, streaming and candidate-lifecycle rows are **future work**, not project commitments.

| Boundary | Agreed | Producer → consumers | Open before implementation |
|---|---|---|---|
| Source/manifest | Yellow Taxi January 2024 manifest/receipt v1; raw inputs unchanged; small subset first | Tim → processing and both task owners | Broader files/period, lookup version, dataset quality/coverage rules |
| Cleaned trips/common features | Spark cleaning and schema normalization | Tim → Kaushik and Tramy | Field mapping, types, quality rules, time semantics, common feature definitions |
| Demand dataset | [January v1 zone-hour pickup targets](#january-hourly-demand-targets-v1) | Tim → Kaushik | Broader coverage/DST, source availability, feature and serving contracts |
| Fare dataset | Trip-level fare estimation; local pilot targets pre-trip metered `fare_amount` ([consumer defaults](#verified-local-consumer-defaults)) | Tramy → fare training/serving | Team acceptance of fare definition, prediction time, available features, exclusions |
| Historical replay | Held-out chronological historical trip events through Kafka | Tim → Spark streaming ingestion | Event schema/topic/key/identity, clock/speed/order, simulated availability and reset |
| Streaming aggregation → scoring | Spark Structured Streaming updates feed fixed-model demand inference | Tim → Kaushik; contract jointly defined | Event-time/window/lag semantics, interface, triggers, checkpoint/recovery and duplicate policy |
| Model handoff | Spark MLlib models; MLflow tracking; independent task versions and gated manual activation | Task model owners → Kaushik (serving), Tramy (UI/results) | Artifact structure, retrieval, preprocessing/runtime and verified reload mechanisms; numerical checks |
| Candidate lifecycle | Independent demand/fare versions; scheduled/manual shared pipeline; gated manual activation and rollback | Model owners → execution/serving/UI consumers | Concrete job, worker, scheduler, persistence, authorization and reload mechanisms; numerical checks |
| API/UI | FastAPI demand outputs and separate fare prediction; Streamlit replay/prediction/evaluation views. Local routes are implemented as [proposed defaults](#verified-local-consumer-defaults) | Kaushik → Tramy; Tim supplies replay/observed-count information | Team review of routes/payloads/errors, live prediction storage/retrieval, evaluation access and refresh |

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

**January v1 is now authorized and versioned:** [validation contract](VALIDATION.md), [machine-readable version 1](../configs/contracts/yellow-january-v1.json). It routes original trip occurrences to accepted/quarantine using pickup NTZ presence, January bounds and geographic pickup mapping only. Original values/types and unrelated nulls are preserved, with explicit reasons/quality/provenance columns. No common features or prediction-target schema is established by this step. Remaining broader rules in this section are TBD beyond this limited accepted contract.

**Agreed grain:** a retained source trip record after documented quality decisions. There is no agreed reliable natural trip primary key. Do not blindly deduplicate identical-looking trips; document evidence and approval before deduplication. Any technical lineage identifier would need its own generation and rerun contract.

| Logical content to define | Fields/types/constraints status |
|---|---|
| Trip time information | Source mapping, timestamp types, timezone, daylight-saving handling, null/invalid/range policy TBD |
| Taxi-zone references | Pickup/drop-off mappings as needed, ID types, valid lookup domain, unknown-zone behavior TBD |
| Trip and fare measurements | Included source columns, units, numeric types, nullability, valid ranges and exclusion policy TBD |
| Common features | Names, formulas, types, availability time, and consumers TBD |
| Lineage and quality | Source linkage, rejection reasons, reconciliation counts, retention format TBD |

For January v1, source-multiset reconciliation, unique-key geographic lookup handling, explicit zone reasons and narrow publication/reuse are defined in Validation. Broader schema drift/mapping rules remain open. Detailed table structures must distinguish original fields from the six added validation columns; no trip primary key is claimed.

## Demand features and target

**Agreed:** aggregate observed pickups by taxi zone/hour and predict next-hour pickup counts. These counts are not unmet demand or available supply.

### January hourly demand targets v1

[D-011](DECISIONS.md#d-011--january-hourly-demand-targets) authorizes this historical batch contract. Tim supplies the output to Kaushik. The grid has one row per geographic pickup zone in the pinned January validation lookup and one row per hour in `[2024-01-01 00:00:00, 2024-02-01 00:00:00)` for each zone. The composite key is `(zone_id, pickup_hour)`.

| Field | Spark type | Contract |
|---|---|---|
| `zone_id` | `int` | Required. TLC geographic pickup location ID under the [validation rules](VALIDATION.md#zone-lookup), including EWR. |
| `pickup_hour` | `timestamp_ntz` | Required. Source clock hour at its start, with minute, second and fractional second zero. |
| `pickup_count` | `bigint` | Count of accepted pickup occurrences in `[pickup_hour, pickup_hour + 1 hour)`. Nonnegative when covered and null when missing. |
| `coverage_status` | `string` | Required. `covered` for verified monthly input coverage or `missing` for a known uncovered hour. |

The Parquet reader exposes nullable fields. The producer validates required values and keys at readback. A covered hour with no accepted pickups has count zero. A known uncovered hour has a null target. The verified monthly TLC file, matching receipts, and validation evidence support January input coverage, with no documented source gap for this batch. The file can omit real pickups, and it supplies no arrival timestamps to establish issue-time availability. The January job requires the sum of published counts to equal the verified accepted row count and fails if known gaps would hide accepted records.

The target is the recorded pickup count for the hour starting at `pickup_hour`. At that hour's start, a forecast can use only information available by the issue time. Preserve the source NTZ clock values. Timezone interpretation, DST behavior for other months, source latency, and feature definitions remain open. The dated January evaluation split and lag history handling are in the [team handoff](handoffs/demand-and-serving.md#kaushik--demand-model-evaluation-and-serving).

The producer stages and checks Parquet before publishing to a separate identity-scoped directory. The report records lineage, schema, coverage, counts and file inventory. The [runbook](RUNBOOK.md#january-hourly-pickup-targets) covers exact input selection, immutable reuse and verification. Serving still depends on the separate streaming and scoring contracts below.

### January batch delay simulation v1

[D-012](DECISIONS.md#d-012--january-batch-delay-pilot) defines the January experiment. Tim supplies one row per `(scenario, zone_id, issue_hour)` for each geographic zone and each source-clock hour from Jan 25 through Jan 31. All three scenarios use the same keys. `target_hour` equals `issue_hour`, which is the start of the predicted hour. The NTZ clock is preserved.

| Field | Spark type | Meaning |
|---|---|---|
| `scenario` | `string` | `complete`, `spread`, or `concentrated`. Use to group results. |
| `zone_id` | `int` | Geographic TLC zone ID. |
| `issue_hour`, `target_hour` | `timestamp_ntz` | Start of the forecast hour in the source clock. |
| `target_pickup_count` | `bigint` | Published pickup count for the target hour. Evaluation only. |
| `target_coverage_status` | `string` | Target source coverage. Evaluation only. |
| `observed_previous_hour_pickup_count` | `bigint` | Covered count at `t−1` less the simulated withheld count. Null for missing source coverage. |
| `previous_hour_coverage_status` | `string` | Published coverage of the previous hour. |
| `delayed_pickup_count` | `bigint` | Simulated number withheld for this zone and issue hour. Always zero in the control or with missing prior-hour coverage. Diagnostic only. |
| `simulated_incomplete_history` | `boolean` | True when a positive count was withheld at this issue time. Use for fallback routing. |
| `restored_two_hours_ago_pickup_count` | `bigint` | Published count at `t−2`. Any pickups withheld at the preceding issue time are available again. |
| `two_hours_ago_coverage_status` | `string` | Published coverage at `t−2`. |
| `weekly_lag_pickup_count` | `bigint` | Published same-zone count at `t−7 days`, identical across scenarios. |
| `weekly_lag_coverage_status` | `string` | Published coverage of the weekly lag. |

Coverage fields retain `covered` or `missing` from the hourly source, with counts null only for missing coverage. A covered zero stays an observation. The simulation flag describes withholding, and underlying source coverage remains separately available. Parquet exposes nullable fields. Key, status, flag, and withheld count values are required in validated rows.

Score from the sibling `scoring/` Parquet and select the frozen model's explicit feature list. The scoring projection physically excludes both evaluation-only target fields and `delayed_pickup_count`, which can reconstruct the undegraded previous count when combined with the observed count. It retains the issue/target identifiers, lag values, source coverage, and simulation routing flag. Use `scenarios/` to join evaluation labels to predictions after scoring. Field metadata records the roles in the Spark schema.

The pilot requests the integer floor of 10% of covered prior-hour pickups. Spread samples across all covered geographic zones. Concentrated samples only across the ten zones ranked highest by Jan 1–21 covered pickups, with ties by ascending zone ID. The smaller available capacity caps both budgets at each issue hour. Each treatment independently samples without replacement by ordinal slots in ascending zone ID order, using seed 226 and a SHA-256-derived seed for each issue hour and scenario. The report records the frozen ranking, allocation rule, realized budget, shortfall and affected-zone counts per issue hour. Historical arrival times are unavailable, so lag availability and withholding here are experiment assumptions. The observed source targets and weekly lag stay fixed.

See the [runbook](RUNBOOK.md#january-batch-delay-simulation) for immutable publication and readback and the [team handoff](handoffs/demand-and-serving.md#tim--shared-inputs-experiment-and-replay) for actual results.

## Historical replay and streaming contracts

**Status update (2026-12-03, [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)):** only the January 2024 Midtown Center pilot below was built. Replay for the final full-span models is future work, and the broader contracts here remain open.

**Agreed (as originally accepted):** Kafka historical replay and Spark Structured Streaming were committed deliverables under [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming). Replay events update features and invoke the fixed active demand model; they do not retrain it. Scheduled/manual candidate retraining is a separate lifecycle under [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). Timothy and Kaushik jointly define the aggregation-to-scoring contract, with each responsible for their own component's correctness.

The bounded [Midtown Center replay pilot](worklogs/january-kafka-replay.md#artifact-identities-and-event-layout) uses a dedicated topic with aggregate count deltas and simulated availability. The cutoff admits only available history from closed source hours. The checkpoint resumes for the next issue hour and restores the withheld count, with the forecast already published. These conventions apply to this pilot. The broader replay contract remains open.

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

**Agreed grain:** trip-level prediction. **TBD:** whether the target means base fare or another amount, its currency/unit/type, exclusions, null/range policy, and prediction moment. The January and February experiments use `fare_amount` in USD with a geographic drop-off zone and a finite positive fare, with recorded pickup time as a proxy for requested time; see the [fare handoffs](START_HERE.md#artifact-lineage). That pilot choice is not yet a team-accepted contract.

Candidate feature categories for review include zone/time information and trip characteristics available at the agreed prediction moment; these are illustrative, unapproved examples, not a feature list. Actual post-trip distance is not automatically available pre-trip. Its use requires an explicit scenario and availability contract; the same review applies to duration and other post-trip measurements.

Before acceptance: define feature names/types/order, required versus optional inputs, missing/unseen category behavior, units, source mappings, target leakage exclusions, chronological splits, preprocessing fit boundaries, baselines, and metrics. Keep training and inference transformations consistent.

## Verified local consumer defaults

The combined local app serves `POST /fare/estimate` and `GET /demand/forecast`. The fare target is pre-trip metered USD (`fare_amount`), the estimator is the January plain route median with overall-median fallback, and the accepted request time has no effect. January historical demand uses the weekly forecast as the primary value, with actuals and simulated comparisons from the pinned saved artifact. The February GBT and route-and-time rule have no serving consumer. The isolated replay uses its own output and the frozen January linear model. Exact fields and artifact overrides are in the [combined API handoff](handoffs/combined-api.md) and [Runbook](RUNBOOK.md#one-demo-sequence).

The February pilot preserved the January hourly rules, including eligible zones, covered zero and missing coverage. It checked exact cross-month lags on the NTZ clock. Broader coverage and DST policy remain open.

## API requests and responses

**Status:** FastAPI accepted. Two local demo routes, `POST /fare/estimate` and `GET /demand/forecast`, are implemented and verified with examples in the [combined API](handoffs/combined-api.md) and [demand API](handoffs/demand-api.md) handoffs. Their names and schemas remain proposed pending owner and consumer review. The table lists what acceptance still has to settle.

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

**Status: future-work design, not implemented and not a project commitment.** [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining) accepted it on 2026-11-29; [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models) dropped it from the project on 2026-12-03. If retraining work is resumed, this section is the starting design; field names, payload schemas, infrastructure and numerical thresholds are not finalized.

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
