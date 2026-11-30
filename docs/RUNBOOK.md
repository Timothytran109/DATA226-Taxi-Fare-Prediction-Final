# Runbook

**Maturity: scaffold only; executable setup pending.** Repository inspection on 2026-11-29 found no implemented acquisition, processing, training, Kafka replay, streaming, scoring, serving, container, or CI entry points. No installation or application commands are published here because none were supported by implementation and checks. No full-data processing, replay, scoring, or service startup was verified. See [Status](STATUS.md) and [Architecture](ARCHITECTURE.md).

## Recording a verified procedure

When implementing a procedure, replace its pending section with prerequisites and supported versions, working directory, exact command, configuration/inputs, expected outputs, success/failure signals, write/rerun behavior, verification date/environment/scale, and a task worklog evidence link. Distinguish commands verified on a small subset from full-data execution. Do not publish plausible commands as working instructions.

## Prerequisites — pending

Determine and verify Python, Spark/Java, Kafka connectivity/connectors, dependency, Docker, and operating-system requirements as applicable. Existing Ruff settings are not a dependency specification. No versions or installation steps are approved. No dependencies are installed as part of documentation work.

## Configuration — pending

Define paths, selected source coverage, timezone/daylight-saving policy, task settings, chronological splits, artifact/MLflow access, and environment handling. `.env.example` is empty and `configs/` contains a placeholder. Never place credentials in tracked docs or logs.

## Data acquisition — pending

Implement a selected small-subset download and validation procedure, source/lookup provenance, integrity checks, missing-file handling, and unchanged raw storage. Confirm the manifest contract and output paths in [Contracts](CONTRACTS.md) and [data guidance](../data/README.md). Record measured coverage and volume, not assumptions.

## Processing and features — pending

Document Spark cleaning and normalization, input/output reconciliation, join checks, accepted feature contracts, and repeatable writes. Validate time handling, incomplete source coverage versus zero pickups, and lag information availability before temporal feature construction.

## Training and evaluation — pending

Document chronological split configuration, fitted preprocessing boundaries, baseline/model execution, metrics and units, MLflow run references, and artifact retrieval. Cover both tasks. Verify a small model/preprocessing reload before handoff; do not invent run IDs or results.

## Scheduled/manual retraining and model management — pending implementation

Accepted design is authoritative in the [lifecycle contract](CONTRACTS.md#retraining-and-model-lifecycle) and recorded in [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). No worker, scheduler, management UI, training command, activation command or authorization mechanism is implemented or selected here.

Once implemented, verify and document these operator procedures with actual evidence:

1. Select demand or fare on **Model Management**, inspect planned dates and validated snapshot/manifest, and confirm full coverage under the [window policy](CONTRACTS.md#coverage-and-chronological-separation). Report insufficient coverage/lineage conflicts; never silently shorten the window or consume reserved final test/replay data.
2. Submit **Train candidate** as an authorized operator and receive a job ID promptly. Verify scheduled requests use the same background pipeline, real-calendar cadence, and same-model concurrency guard. Observe queued/running/evaluating/completed/failed status while the current version keeps serving.
3. Inspect MLflow/job records, actual artifacts, incumbent/candidate comparison on the same later unseen month, and check results. Validate earlier tuning boundaries. A failed run needs failure evidence, not a fabricated artifact; completed status does not imply eligibility.
4. Use **Activate candidate** only when agreed checks passed, including the still-TBD numerical/zone criteria. Verify the selected task version/preprocessing is loaded by all relevant serving/scoring consumers; metadata/alias changes alone are insufficient. Verify prediction version attribution and independent demand/fare activation.
5. Keep prior versions retrievable and verify rollback loading. Document partial reload/recovery and in-flight prediction handling once those designs are agreed. Never claim successful activation/rollback from a pointer update alone.

Exact mechanisms, command/API payloads, schedule anchor/timezone, retention, statuses on execution failure/restart, and evidence locations remain TBD. Retraining can be demonstrated separately from historical replay. Label any proposed reduced-data mode or historical schedule simulation clearly; do not silently replace full evaluation or use replay time as the real calendar.

## Services and UI — pending

Document fixed demand model/runtime loading, prediction storage/retrieval, accepted API requests/responses/errors, separate interactive fare prediction, Streamlit refresh/replay visualization, and shutdown/recovery after implementation. The demand flow is committed to streaming-driven fixed-model inference; scoring placement/trigger mechanics, retrieval, and refresh remain unresolved. Use **Historical replay — live processing**. No ports, routes, container topology, or startup commands are selected here.

## Kafka historical replay and streaming — pending committed procedures

Build batch ingestion/cleaning and evaluated models first, then integrate streaming. This is implementation order, not reduced scope; see [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming). Tim owns replay/Kafka/Docker and streaming ingestion/aggregation; Kaushik owns demand features/scoring consistency; they jointly define the [aggregation-to-scoring contract](CONTRACTS.md#historical-replay-and-streaming-contracts).

Before publishing executable procedures, agree and document:

1. Held-out chronological replay coverage and permitted historical lag initialization; no future data or post-trip fields exposed at pickup time for pickup forecasts.
2. Kafka schema/topic/key/identity, simulated replay clock/speed/order, timestamp/timezone/daylight-saving semantics, and field availability.
3. Spark event-time/watermark/late-event policy, window completion, forecast issue times, aggregation/feature interface, checkpoints and recovery.
4. Fixed active-model scoring and preprocessing/runtime handoff; replay does not retrain or implicitly activate models. Separate retraining follows the lifecycle contract. Updated inputs trigger scoring without a guarantee of changed numerical predictions.
5. Prediction output identity/storage/retrieval, dashboard refresh/progress/count views, and matching forecast/actual target-hour comparisons.
6. Duplicate disposition, replay/run separation, reset of relevant offsets/state/checkpoints/outputs, and reproducible restart/reset checks. Do not publish destructive cleanup instructions before paths and lifecycle are agreed.

All concrete choices and startup/reset commands remain pending. No exactly-once guarantee is established. Record actual bounded replay, restart/recovery, and reset evidence before claiming reproducibility.

## Validation — pending application procedures

Add commands for small fixtures, contract tests, rerun checks, model reload/inference checks, and lightweight CI only after implementation. State the environment and scope of evidence. The [bootstrap worklog](worklogs/documentation-bootstrap.md) records the initial documentation-only checks; these do not validate the application.

The [scope-update worklog](worklogs/streaming-scope-update.md) records replay documentation checks; the [retraining worklog](worklogs/retraining-design.md) records this update's checks. Review the [proposed demo acceptance criteria](PROJECT.md#proposed-demo-acceptance-criteria--pending-team-review) before converting them to checks. Include event availability/leakage, lag context, late events, duplicate/reset/recovery, target-hour alignment, and UI freshness tests as appropriate to accepted contracts. For retraining implementation, verify window eligibility/no shortening, clean shared evaluation, protected final data, failed-job records, concurrent-request prevention, authorized gates, serving continuity, actual version reload/rollback and prediction attribution.

## Troubleshooting — investigation guide, not observed failures

| Symptom when implementation exists | Evidence to inspect | Coordination |
|---|---|---|
| Missing files or unexpected schema | Manifest, source coverage, observed schema, normalization rules | Tim and affected data consumers |
| Row-count inflation or loss | Join cardinality, unmatched keys, retained/rejected counts | Producer/component owner |
| Incorrect hour/lag behavior | Timezone, daylight-saving handling, issue time, source completeness | Tim and Kaushik |
| Model reload or prediction mismatch | Runtime, fitted preprocessing, feature order/types, model/data identity | Model owner and Kaushik |
| UI request/result mismatch | Accepted API schema, availability, evaluation retrieval | Kaushik and Tramy |
| Replay/observed-count discrepancy | Event identity/order/coverage, clock, late-event policy, offsets/state/checkpoints, reset/run boundaries | Tim; Kaushik for feature/scoring effects |
| Forecast timing or stale display | Simulated issue/target hours, lag availability, scoring outputs/retrieval, refresh state | Kaushik and Tramy, with Tim for aggregation |
| Ineligible training or comparison | Full validated window, snapshot, current/candidate lineage, reserved final period, chronological tuning boundaries | Task model owner and data owner |
| Activation claims but old version serves | Actual consumer-loaded version/preprocessing, prediction attribution and reload confirmation; alias metadata alone is insufficient | Serving/scoring and task model owners |

Record actual failures and attempted repairs in the task worklog. Follow the bounded repair limit in [AGENTS.md](../AGENTS.md) and assign compatibility fixes to their originating component owners.
