# Decisions

Accepted direction here is supported by the user's supplied context. Records dated 2026-11-29 document that direction now; they do not imply earlier team meetings or approvals. Implementation and verification are tracked in [Status](STATUS.md).

Original-source availability and verification statements inside earlier records reflect their recording context. The sources are now reviewed; [D-007](#d-007--original-proposal-and-current-scope-authority) and the [Project reconciliation](PROJECT.md#source-authority-and-proposal-differences) provide the current source roles without rewriting that history.

## Record format

Use a unique identifier, title, actual recording date, status (`Proposed`, `Accepted`, `Rejected`, or `Superseded`), context/source, decision, rationale, consequences, and superseded decision identifiers (or `None`). For proposals, name affected owners and what review/evidence is needed. Keep history; when replaced, link both old and new records. Private chat suggestions are not accepted decisions.

## D-001 — Project identity and shared scope

- Date: 2026-11-29.
- Status: Accepted (supplied context).
- Source/context: documentation task request identifies NYC Taxi Intelligence as the DATA 226 final project and corrects the proposal's reported DATA 228 heading.
- Decision: use NYC TLC Yellow Taxi data for next-hour zone pickup counts and trip fare estimation; follow ownership and requirements in [Project](PROJECT.md).
- Rationale: provide a shared scope and responsibility boundary for the three-person project.
- Consequences: assess both tasks and coordinate producer/consumer changes; assignment details still require original-source verification.
- Supersedes: None.

## D-002 — Core stack and stretch boundary

- Date: 2026-11-29.
- Status: Superseded by [D-005](#d-005--committed-historical-replay-and-streaming) on 2026-11-29. The original record below is retained as history, not current scope guidance.
- Source/context: requested end-to-end system and explicit stretch-goal boundary.
- Decision: plan Spark processing/MLlib, MLflow, FastAPI, Streamlit, Docker, documented pipelines, and lightweight GitHub Actions checks. Kafka replay and Structured Streaming are stretch goals.
- Rationale: focus the core project on a reproducible historical-data workflow and demonstration.
- Consequences: versions, physical storage, orchestration, serving mode, MLflow topology, and deployment configuration still require design work. No working capability is implied.
- Supersedes: None.

## D-003 — Incremental data scope

- Date: 2026-11-29.
- Status: Accepted (supplied context). The final dataset period is now set by [D-014](#d-014--final-scope-full-span-batch-models) (2026-12-03); subset-first development is complete.
- Source/context: proposal reportedly suggested 2019–2025; user explicitly leaves final period unresolved.
- Decision: develop on a small subset before expansion; do not finalize the dataset period yet.
- Rationale: validate correctness and resource needs before scaling.
- Consequences: file selection, measured volume, coverage, and evaluation windows remain open; do not claim full-data processing.
- Supersedes: None.

## D-004 — Shared instructions and task worklogs

- Date: 2026-11-29.
- Status: Accepted (supplied context).
- Source/context: required shared reading flow, recording, and handoff requirements.
- Decision: [AGENTS.md](../AGENTS.md) is the canonical assistant starting point; one [worklog](worklogs/README.md) per task also serves as its handoff. Keep functional folder names.
- Rationale: make project context and evidence available across assistants and teammates.
- Consequences: update logs at meaningful milestones and include them with relevant documentation in PRs; worklogs are shared only after commit/push. Preserve the empty legacy `docs/handoffs/` placeholder without introducing a competing process. Instructions alone do not enforce behavior.
- Supersedes: None.

## D-005 — Committed historical replay and streaming

- Date: 2026-11-29 (recorded on the current task date).
- Status: Accepted in part; [D-006](#d-006--scheduled-and-manual-candidate-retraining) supersedes any interpretation excluding separate scheduled/manual retraining and clarifies the fixed active model/explicit activation boundary. Replay/streaming commitments remain accepted. Original text below is preserved as history.
- Status update 2026-12-03: [D-014](#d-014--final-scope-full-span-batch-models) records that the replay was **not run on the final full-span models**. The verified January 2024 replay pilot remains a working prototype; replay for the full-span models is future work.
- Source/context: the user accepted Kafka historical replay and Spark Structured Streaming as committed deliverables, replacing D-002's stretch designation.
- Decision: retain Spark batch ingestion/cleaning, demand and fare MLlib training/evaluation, MLflow experiment/artifact tracking, FastAPI, Streamlit, Docker environments, pipeline integration, and lightweight CI. Add required held-out chronological historical trip replay through Kafka, Spark Structured Streaming ingestion/aggregation and feature preparation, and updated demand forecasts using the fixed trained demand model. Newly available events update features and trigger inference at defined simulated forecast times. Online model retraining is outside the agreed scope. Use the dashboard label **Historical replay — live processing**; the source is not an external live feed. Interactive fare prediction remains separate.
- Rationale: reflect the accepted batch-plus-streaming project direction and distinguish historical replay from live external data and online learning.
- Consequences: build batch/model foundations first, then integrate streaming; this is implementation order. Replay must not expose future information, and pickup forecasting must not require post-trip fields at pickup time. Tim owns replay/Kafka/Docker and streaming ingestion/aggregation; Kaushik owns demand feature consistency/scoring, MLflow, and FastAPI; Tramy owns replay visualization/refresh alongside fare/dashboard work. Tim and Kaushik jointly define the aggregation-to-scoring contract; component correctness remains with its owner. See [Project](PROJECT.md#ownership) for complete responsibilities and [Contracts](CONTRACTS.md#historical-replay-and-streaming-contracts) for unresolved designs. No exactly-once guarantee or working capability is established. [Demo criteria](PROJECT.md#proposed-demo-acceptance-criteria--pending-team-review) remain proposed pending team review.
- Supersedes: [D-002](#d-002--core-stack-and-stretch-boundary). D-001, D-003, and D-004 remain in effect.

## D-006 — Scheduled and manual candidate retraining

- Date: 2026-11-29.
- Status: **Superseded by [D-014](#d-014--final-scope-full-span-batch-models) on 2026-12-03 — dropped from the project; future work only.** Never implemented. Original record below is preserved as history.
- Source/context: the user accepted independent demand/fare model lifecycles and scheduled/manual retraining, evaluation and operator-controlled activation.
- Decision: adopt the [retraining and model lifecycle contract](CONTRACTS.md#retraining-and-model-lifecycle) as the authoritative behavior. It defines the three-month real-calendar schedule and manual shared pipeline, from-scratch rolling training/evaluation windows, untouched final project test/replay period, incumbent comparison, all-attempt records, background jobs, operator controls, gated manual activation, actual consumer reload, version attribution and rollback.
- Rationale: allow evaluated replacement candidates without stopping current predictions or conflating historical replay with learning or activation.
- Consequences: replay continues using the fixed active model; new replay events do not retrain it. Separate candidate retraining can be demonstrated, but does not change active models automatically. Numerical checks, zone-level regression limits, infrastructure, scheduling anchor, data eligibility/reserved dates and execution/reload protocols remain TBD; no working scheduler, job, artifacts, authorization or reload is claimed. A reduced-data training demonstration may be proposed only with explicit labelling and no silent replacement of the full evaluation model.
- Supersedes: D-005 only for the blanket retraining exclusion/its interpretation and clarification of activation; preserves its committed historical replay/streaming design. D-001, D-003, and D-004 remain effective; D-003's subset-first development does not waive full retraining-window eligibility. Replaces earlier unspecified promotion behavior with the accepted contract while retaining unresolved thresholds/mechanisms.

## D-007 — Original proposal and current scope authority

- Date: 2026-11-29.
- Status: Accepted (explicit user instruction). Its instruction not to roll back scheduled/manual retraining is superseded by [D-014](#d-014--final-scope-full-span-batch-models) (2026-12-03); source-authority roles remain in effect.
- Source/context: the user identifies `docs/references/project-proposal.pdf` as the original proposal and directs preservation of later accepted scope. Both proposal and course guidelines are now available and reviewed; see [source reconciliation](PROJECT.md#source-authority-and-proposal-differences).
- Decision: preserve the proposal as historical evidence, not current scope authority. Use Project and accepted decisions for current scope, Contracts for accepted lifecycle/interfaces, and the guidelines for course requirements. Later accepted project decisions take precedence over conflicting proposal language; do not roll back committed Kafka/Structured Streaming or every-three-month scheduled/manual retraining to the proposal's initial plan.
- Rationale: distinguish the original submission from the evolved accepted design and keep source provenance transparent.
- Consequences: record proposal/current-design differences in Project, including the DATA 228 heading, optional streaming, unspecified retraining lifecycle, initial period and rigid size wording. Preserve PDF contents and prior decision/worklog history. D-005's streaming commitments and D-006's retraining/activation behavior remain accepted and unimplemented. Originality, final data scope, technical TBDs and instructor notification evidence remain unresolved; source review is not implementation or instructor-approval evidence.
- Supersedes: no accepted scope decision. Replaces current source-unavailable/awaiting-verification guidance with the reviewed-source record; historical task-time statements remain intact.

## D-008 — Initial raw storage and pipeline environment

- Date: 2026-11-29.
- Status: Accepted storage/task direction; runtime choices selected for this implementation.
- Source/context: user authorizes the initial single-container pipeline and synthetic check. No package manager/dependency metadata previously existed beyond Ruff settings.
- Decision: raw Yellow Taxi files use `data/raw/yellow/year=YYYY/month=MM/` without spaces around `=`. Future ingestion creates directories automatically and leaves raw bytes unchanged. Keep reviewable source manifests in `configs/source-manifests/`, outside ignored generated data; manifest format remains TBD. Field definitions in the newly supplied dictionary do not finalize observed schemas, cleaning or prediction contracts.
- Runtime choice/rationale: pip plus exact, hash-checked runtime/build locks is sufficient for the small initial environment. Python 3.12.10 matches the existing Python 3.12 tooling; PySpark 3.5.6 supports Python 3.8+ and Java 17, so select Temurin JRE 17.0.15+6. Official base image indexes are digest pinned. These are deliberately fixed compatible versions, not a claim to be newest; refresh/version upgrades require rechecking and smoke verification. Compatibility references and commands are in [Runbook](RUNBOOK.md#initial-pipeline-container).
- Consequences: `pipeline` runs local Spark (`local[2]` default), non-root, with local data/artifact mounts and no full-repository mount. No shared storage or other service is established. OS packages still resolve from Debian repositories, so the pins do not promise a bit-for-bit reproducible image. Download metadata/local hashes do not independently prove TLC authenticity. Preserve the nonempty misplaced raw tree until validated migration. Docker implementation is scoped to environment and smoke checks; Kafka streaming, quarterly retraining, ingestion, CI and serving retain their existing commitments without being implemented here.
- Supersedes: only earlier unresolved initial raw-location/environment/dependency guidance. D-005/D-006/D-007 remain in effect; other design TBDs remain open.

## D-009 — Initial manifest-driven January acquisition

- Date: 2026-12-01.
- Status: Implementation policy selected within the user's authorized one-month ingestion task; verification evidence is separate.
- Source/context: explicitly implement the previously missing milestone, preserve the misplaced file, acquire a fresh official copy, and provide traceable safe reruns/recovery.
- Decision: use the version-controlled January 2024 manifest and installed `taxi-ingest` CLI; stream into destination-local temporary files, inspect Parquet metadata, publish without replacing existing names, and retain an ignored version-1 acquisition receipt. Use an exclusive lock, immutable verified reuse without HTTP/history rewriting, and operator review for incomplete/unverified states. See [Ingestion contract](INGESTION.md) for exact fields, timeout/retry/publication/recovery behavior.
- Rationale: small reusable acquisition foundation with traceability and conservative collision/crash handling, without implementing cleaning or ingestion of other months.
- Consequences: PyArrow 19.0.1 is a pinned metadata dependency. Only the required manifest is added to the Docker context/image. Hard-link publication requires filesystem support and is not a multi-file/power-loss transaction; orphan states fail closed rather than fabricate history. Old raw copy is never silently adopted, moved or deleted. Read-only Spark observations are separate from source-month selection and model/cleaning contracts. Actual runtime results are in the [implementation log](worklogs/one-month-ingestion-implementation.md).
- Supersedes: earlier no-implementation/manifest-schema-TBD guidance for this one-file acquisition only; historical NOT IMPLEMENTED evidence remains dated. D-005/D-006 and existing source-authority decisions remain unchanged.

## D-010 — January pickup eligibility and retained quarantine

- Date: 2026-12-01.
- Status: Accepted (explicit user authorization); contract documented before code.
- Source/context: implement January validation/processing with non-null usable pickup, January bounds and recognized geographic pickup mapping; preserve every source occurrence and all other source values/nulls.
- Decision: adopt [January contract v1](VALIDATION.md) and its machine-readable configuration. Quarantine any failing row with all applicable reasons; retain quality anomalies separately. Use the unique official TLC lookup with explicit Unknown/Outside-of-NYC non-geographic categories, including geographic EWR. Validate join cardinality, source-field multisets, schemas, eligibility and reason coverage on output readback. Publish accepted/quarantine plus report in a batch-identified output root; verify/reuse immutably rather than append/overwrite.
- Rationale: make eligibility explicit, auditable and reversible without silently cleaning other data or inventing a trip key.
- Consequences: zero and over-20-mile records can remain accepted. No speed/fare/duration/distance rejection thresholds. Raw data/receipt remain unchanged; timestamp_ntz preserved without conversion. New York local time is proposed and unverified. No prediction target, hourly features, models, Kafka or retraining implemented. Exact evidence and limitations belong in the [task worklog](worklogs/january-trip-validation.md).
- Supersedes: January-specific eligibility, quarantine, quality-flag and output/reuse TBDs only. Other temporal/model/feature contracts and prior accepted streaming/retraining commitments remain unchanged.

## D-011 — January hourly demand targets

- Date: 2026-12-02.
- Status: Accepted for the authorized January aggregation and handoff.
- Decision: derive one row per geographic TLC pickup zone and source-clock hour of January 2024 from the pinned validation output. Preserve timestamp_ntz clock values. Count each accepted pickup occurrence in its hour, with zero under verified input coverage and a null target for known gaps. Record exact input and output lineage in a separate immutable publication.
- Evidence and limits: the pinned publication validates the monthly input, which may omit real pickups. See the [January hourly target contract](CONTRACTS.md#january-hourly-demand-targets-v1) for the schema and issue-time boundary, and the [worklog](worklogs/january-demand-hourly.md) for runtime evidence.
- Ownership: Tim supplies January targets to Kaushik. Kaushik owns demand features and evaluation. Broader coverage and streaming/scoring semantics remain open.

## D-012 — January batch delay pilot

- Date: 2026-12-02.
- Status: Authorized for the January batch experiment.
- Decision: use Jan 1–21 to freeze ten concentrated zones by covered pickup rank and Jan 25–31 as the shared issue and target window. Compare complete, spread and concentrated history at the same matched budget, requested at the floor of 10% of covered pickups in the preceding hour. Restore withheld occurrences at the following issue hour. Preserve targets, the weekly lag and source coverage.
- Implementation: use seed 226 for deterministic sampling by pickup count capacities. Publish scoring inputs separately from evaluation targets and withheld-count diagnostics. See the [pilot contract](CONTRACTS.md#january-batch-delay-simulation-v1) and [worklog](worklogs/january-demand-delay-simulation.md).
- Ownership: Tim publishes the batch scenarios. Kaushik owns model evaluation and the weekly fallback comparison. The pilot leaves actual arrival-time and streaming availability semantics open.

## D-013 — Current handoff serving defaults and research boundaries

- Date: 2026-12-02.
- Status: Recorded implementation and verified results. Any production promotion requires a separate decision. For the final demo, its serving defaults are superseded by [D-014](#d-014--final-scope-full-span-batch-models); the January combined app remains earlier history.
- The local combined app uses the saved January weekly demand forecast and plain January route-median fare export. Replay uses the frozen January linear model in its isolated pilot. The February GBT and route-and-time fare rule remain offline; CatBoost stopped before test. The four MLflow runs were imported after training.
- The [teammate index](START_HERE.md) links the paired results and owner evidence. March fare confirmation, a new export, and a reviewed change to requested-time handling are pending. D-006 remains accepted design.

## D-014 — Final scope: full-span batch models

- Date: 2026-12-03.
- Status: Accepted (final scope confirmed by the team; recorded from Kaushik's task request).
- Source/context: the team confirmed the final project scope after the 14-month training run. Verified figures are in [Final results](FINAL_RESULTS.md); this record does not repeat them.
- Decision:
  - The final models train on all of 2023, validate on January 2024 and test on February 2024. The dataset is the 14 months 2023-01 to 2024-02 (about 6.4 GB uncompressed), trained by [`fullspan_train.py`](../src/taxi_intelligence/models/fullspan_train.py).
  - Served models: linear regression for demand and 2023 route medians for fare, through [`serving/fullspan_app.py`](../src/taxi_intelligence/serving/fullspan_app.py) and [`dashboard/fullspan_app.py`](../src/taxi_intelligence/dashboard/fullspan_app.py).
  - Scheduled/manual retraining, 12-month rolling windows, model management and candidate activation ([D-006](#d-006--scheduled-and-manual-candidate-retraining)) are dropped and become future work.
  - The Kafka + Structured Streaming replay ([D-005](#d-005--committed-historical-replay-and-streaming)) was not run on the final data. It remains a working January 2024 prototype; replay for the full-span models is future work.
- Rationale: deliver a verified batch pipeline at the agreed data size within the course deadline, with honest scope boundaries.
- Consequences: the January/February 2024 artifacts, verified bundle, combined app and delay pilot remain as earlier history and are not the final results. Open issues are listed in [Final results §13](FINAL_RESULTS.md#13-open-issues). The [retraining contract](CONTRACTS.md#retraining-and-model-lifecycle) is kept as future-work design, not a commitment.
- Supersedes: D-006 (dropped); D-005 for the full-span models; D-003's open dataset period; D-007's no-rollback instruction for retraining; D-013's serving defaults for the final demo. D-001 and D-004 remain in effect.

## Proposals awaiting decisions

[D-014](#d-014--final-scope-full-span-batch-models) settles the dataset period for the final project. The replay and retraining rows below are future work, not open commitments.

No design proposals are accepted by this list. Use new records when concrete options and evidence are ready.

| Topic | Review participants | Evidence needed |
|---|---|---|
| Dataset period, temporal semantics, quality and feature contracts | All component owners | Small source inspection, coverage, availability/leakage review |
| Original contribution and evaluation policy | Everyone | Prior-work review, feasible baselines and chronological evaluation plan |
| Replay time/availability, recovery, aggregation-to-scoring and retrieval/refresh contracts | Tim and Kaushik jointly for aggregation/scoring; Tramy for UI consumers | Leakage review, small reproducible replay/reset/recovery evidence and interface checks |
| Storage, execution, tracking and model runtime handoff | Tim, Kaushik, Tramy for affected consumers | Small reproducible integration and resource constraints |
| Retraining execution/authorization and verified version switching | Model, API/UI and integration owners; infrastructure ownership TBD | Full-window eligibility/lineage examples, agreed checks, job concurrency/recovery and reload/rollback evidence; see lifecycle contract |
