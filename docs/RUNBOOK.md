# Runbook

## Initial pipeline container

Implemented: a single local-Spark `pipeline` service and synthetic smoke command, not TLC ingestion or other product pipelines. Actual evidence is in [Status](STATUS.md) and the [environment worklog](worklogs/pipeline-environment.md).

Prerequisites: Docker Desktop running Linux containers, Compose v2, network access for the initial build, and bind-mount access to this repository drive. Run these PowerShell commands from the repository root; no host Python/Java/Spark installation is needed. Builds download dependencies, never TLC data.

```powershell
docker compose config
docker compose build pipeline
docker compose run --rm pipeline
docker compose run --rm pipeline
docker compose run --rm pipeline taxi-smoke --read-only
```

The two normal runs each create a fresh container, import the installed package, report Python/Java/Spark versions, start Spark, transform three synthetic rows into the asserted two-row result, overwrite only `/app/data/_smoke/pipeline.parquet`, read it back, and stop Spark. The final fresh container reads persisted output without rewriting. Failures return nonzero and log to the terminal. Never run concurrent smoke writes or broadly clean `data/`.

Runtime: Python **3.12.10**, Temurin JRE **17.0.15+6**, PySpark **3.5.6**, Py4J **0.10.9.7**. Python 3.12 matches existing Ruff tooling. Official [Spark compatibility](https://spark.apache.org/docs/3.5.6/) supports Python 3.8+ and Java 8/11/17; [PySpark installation](https://spark.apache.org/docs/3.5.6/api/python/getting_started/install.html) documents pip/local use. Release references: [Python](https://www.python.org/downloads/release/python-31210/), [Temurin](https://github.com/adoptium/temurin17-binaries/releases/tag/jdk-17.0.15%2B6). This is a fixed compatible baseline, not a newest-version claim; refresh deliberately with smoke checks before broad deployment.

No package manager was established. Use pip with hash-checked `requirements.lock` for runtime closure and `build-requirements.lock` for pip/setuptools/wheel. Hashes were checked against PyPI metadata. The package installs non-editably without dependency re-resolution. Dockerfile pins official base image indexes by digest, verified against Registry manifests. Debian OS packages still resolve from mutable repositories; bit-for-bit image reproducibility is not claimed. To update dependencies, change pyproject and corresponding pins/hashes together, review the resolved closure, rebuild and rerun all checks.

Compose binds only `./data:/app/data` and `./artifacts:/app/artifacts`, with no repository/source mount hiding the package. Each teammate has local persistent storage, not a shared service. Runtime UID/GID defaults to 10001; CPU allocation is 2 and Spark defaults to `local[2]`. Smoke verifies writable dedicated `_smoke` directories in both mounts. Host bind permissions override image ownership. On native Linux, grant the selected non-root UID/GID access or set `PIPELINE_UID` and `PIPELINE_GID` to your host IDs for the shell. On Windows, check Docker drive sharing/access. Do not use privileged mode, Docker socket mounts or broad permission resets as workarounds.

Optional local parallelism override:

```powershell
$env:SPARK_MASTER = 'local[1]'
docker compose run --rm pipeline
Remove-Item Env:SPARK_MASTER
```

If `docker version` cannot reach the engine, start/repair Desktop manually and rerun. Do not treat host-only execution as Docker evidence. Kafka/API/UI/MLflow services, source ingestion, training and CI remain future work. `.env.example` is empty because defaults suffice. Product-specific prerequisites/configuration below remain pending.

## Recording a verified procedure

When implementing a procedure, replace its pending section with prerequisites and supported versions, working directory, exact command, configuration/inputs, expected outputs, success/failure signals, write/rerun behavior, verification date/environment/scale, and a task worklog evidence link. Distinguish commands verified on a small subset from full-data execution. Do not publish plausible commands as working instructions.

## Product prerequisites and configuration - pending

The initial runtime and mounts are implemented above. Kafka connectors, future services/training dependencies, data/time/split settings, tracking access and application configuration still need contracts and implementation. No credentials belong in tracked examples.

## One-month TLC ingestion

Implementation uses the [versioned January manifest](../configs/source-manifests/yellow-2024-01.json). The authoritative [ingestion contract](INGESTION.md) describes metadata validation, ignored receipts, immutable reuse and crash/lock recovery. It does not finalize cleaning, model inputs or timezone semantics. Read the [implementation evidence](worklogs/one-month-ingestion-implementation.md) for actual results/platform limitations.

From repository root, PowerShell:

Run in order and stop on any nonzero exit; do not continue against an old image after a failed build.

```powershell
docker compose config --quiet
docker compose build pipeline
docker compose run --rm -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -v
docker compose run --rm pipeline taxi-ingest
docker compose run --rm pipeline taxi-ingest
docker compose run --rm pipeline taxi-inspect --file /app/data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet --month 2024-01
```

The first acquisition must report `acquired`; the second verifies bytes/metadata/receipt and reports `reused` without a full download or rewriting original retrieval metadata. Each Compose run is a fresh container, so the rerun also tests persistence. The tests mount test code read-only, never host application code. `taxi-smoke` is unchanged and can still run independently. The image contains only the required source manifest; it is not downloaded at build time.

Receipt path: `data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet.receipt.json`. Raw files, receipts, locks and partials under data stay ignored. Only manifest metadata belongs in Git. For an isolated diagnostic acquisition use `taxi-ingest --data-root /app/data/_verification/fresh-download`; the manifest remains unchanged and its path below data is retained. Record that generated location; never use it to silently replace canonical outputs.

The existing `data/raw/year=2024/month=01/` file is preserved, not adopted or moved. Compare hashes only after fresh acquisition; equality does not retrospectively establish the old copy's provenance. Inspection reads all rows/columns and reports quality observations separately; it never cleans or rewrites raw records. A final file without a valid receipt or an existing lock requires explicit operator review per the recovery contract, not an overwrite flag. No automatic stale-lock removal is provided.

The earlier [2026-11-30 NOT IMPLEMENTED verdict](worklogs/one-month-ingestion-verification.md) remains historical evidence; see the dated implementation log for new results rather than treating earlier smoke checks as ingestion proof.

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
