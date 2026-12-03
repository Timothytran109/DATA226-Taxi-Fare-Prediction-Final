# NYC Taxi Intelligence

DATA 226 final project — Group 6 (group designation retained from the existing README).

## Problem and goals

Build a reproducible system using NYC TLC Yellow Taxi trip records to study observed pickup activity and estimate trip fares. Two prediction tasks anchor the work: next-hour pickup counts by taxi zone and trip fare estimation. Observed pickups do not directly measure unmet demand or taxi supply.

The system should connect source acquisition and validation, Spark batch cleaning, feature engineering, Spark MLlib training/evaluation, MLflow experiment/artifact tracking, held-out chronological replay through Kafka, Spark Structured Streaming aggregation and feature preparation, fixed-model demand inference, FastAPI, and Streamlit. Interactive fare prediction is a separate serving path. Docker environments, pipeline integration, and lightweight GitHub Actions checks are committed supporting deliverables. The verified Jan–Feb research and current local demo are indexed in [Start Here](START_HERE.md). [Status](STATUS.md) distinguishes verified capabilities from the broader design.

**Final scope ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models), 2026-12-03):** the delivered system is the batch pipeline over 14 months (2023-01 to 2024-02), with training on 2023, validation on January 2024 and test on February 2024. It serves demand linear regression and 2023 route-median fares through FastAPI and Streamlit and logs to MLflow. Results are in [Final results](FINAL_RESULTS.md). Kafka replay for the final models and the retraining lifecycle described below are future work; the paragraph above and the scope list below record the earlier, broader design.

## Scope and exclusions

- **Final (D-014):** 14-month historical batch processing, both prediction tasks, chronological evaluation against baselines, MLflow tracking, FastAPI/Streamlit serving, reproducibility, tests and documentation. Prototype only: the January 2024 Kafka replay. Future work: replay of the final models, CI, and the retraining lifecycle in the bullets below.
- *Earlier scope (superseded where D-014 differs):* Committed: historical batch processing, two prediction tasks, chronological evaluation against simple baselines, tracked experiments/artifacts, Kafka historical replay, Spark Structured Streaming, updated demand features/forecasts, API/UI integration, reproducibility, tests, and documentation.
- Start on a small subset before expanding (done; the final period is 2023-01 to 2024-02 under D-014). The proposal's initial 2019–2025 period was unresolved at the time; select final source coverage only after checking availability, resources, and evaluation needs.
- Build the batch foundation first, then integrate streaming. This is implementation order, not an optional scope designation; see [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming).
- Replay held-out historical trip events, not an external live feed. Use the dashboard label **Historical replay — live processing**.
- Replay events update features and invoke the fixed active demand model at defined simulated forecast times. Separate scheduled/manual retraining and explicit operator activation are accepted under [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining); replay does not train or implicitly activate models.
- Demand/fare versions and activation are independent. Retraining uses a shared scheduled/manual candidate pipeline, later evaluation, gated manual activation, verified consumer reload and retained rollback versions. The authoritative [lifecycle contract](CONTRACTS.md#retraining-and-model-lifecycle) defines the accepted coverage, controls and records; these are design commitments, not implemented capabilities.
- No required database, shared object store, model registry service, or specific orchestrator has been chosen. No requirement for dbt, Snowflake, or Airflow is introduced.
- Originality remains to be established through review of existing public analyses. Do not describe the project as already novel.

## Source authority and proposal differences

Reviewed both complete reference PDFs on 2026-11-29:

- [Project guidelines](references/project-guidelines.pdf) define course requirements (DATA 226, FA26).
- [Original project proposal](references/project-proposal.pdf) records the initial plan. Preserve it as historical source material; it is not the current scope authority.
- This document and accepted [Decisions](DECISIONS.md) define current project scope; [Contracts](CONTRACTS.md) defines accepted behavior and unresolved interfaces. Later accepted decisions take precedence over conflicting proposal language, while course requirements still apply. See [D-007](DECISIONS.md#d-007--original-proposal-and-current-scope-authority).

Do not revert current scope to match the original proposal. Source availability/review does not make proposed technologies, fields, dataset periods, sizes or capabilities implemented or approved. Earlier worklogs retain their accurate task-time statements that the sources were then unavailable.

| Topic | Original proposal evidence | Current accepted position / difference |
|---|---|---|
| Identity | Page 1 heading says DATA 228 and uses NYC Taxi Demand and Fare Intelligence | DATA 226; current project name NYC Taxi Intelligence. Preserve the original PDF heading as historical evidence. |
| Kafka/streaming | Page 1 abstract and technical approach describe Kafka/Spark Structured Streaming as optional | Committed held-out historical replay and streaming deliverables under [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming), with D-006's lifecycle clarification. Batch-first is implementation order. **D-014:** the January 2024 replay is a working prototype; replay for the final models is future work. |
| Retraining/activation | Pages 1–2 mention MLflow experiments/model versions, but specify no recurring candidate/activation lifecycle | Every-three-month real-calendar retraining and manual requests, independent demand/fare versions, evaluation gates, manual activation with verified reload and rollback under [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). Exact rules remain authoritative in the [lifecycle contract](CONTRACTS.md#retraining-and-model-lifecycle). This is a later addition, not an omission to fill from proposal assumptions. **D-014:** dropped from the project; future work only. |
| Dataset period | Page 1 suggests initially 2019–2025 with possible expansion | **Final period (D-014): 2023-01 to 2024-02**, with train 2023, validation January 2024 and test February 2024. Earlier: unresolved under D-003. |
| Size | Page 1 describes exceeding 10 GB as a course requirement | Guidelines page 1 explicitly makes roughly 10 GB a guide rather than a hard rule. Measured Jan–Feb input and projection boundaries are recorded in [Start Here](START_HERE.md#size-and-remaining-work). Final dataset: 6.37 GB decoded in memory, or 1.19 GB as uncompressed Parquet column chunks; see [Final results §1](FINAL_RESULTS.md#1-dataset). |
| Feature availability/evaluation | Page 1 lists source fields/features including distance and refers to held-out evaluation across pages 1–2 | Lists do not approve inference inputs. Contracts require simulated-time availability, no post-trip inputs at pickup time for pickup forecasts, chronological evaluation and a protected final test/replay period. Fare target/inputs and detailed interfaces remain TBD. |

## Assignment requirements and deliverables

**Source status: verified against the supplied [guidelines](references/project-guidelines.pdf), pages 1–2, on 2026-11-29.** This replaces the earlier supplied-context-only summary; it does not verify project completion. The proposal's DATA 228 heading is a source discrepancy, not a change to the course.

| Verified requirement | Planned evidence / deliverable |
|---|---|
| Collection and processing | Provenance/coverage manifest, validation evidence, Spark cleaning |
| Machine learning | Demand and fare models, baselines, chronological evaluation |
| Deployment and lightweight UI | FastAPI predictions and Streamlit demonstration |
| Reproducibility | Documented pipelines, environment, configuration, and rerun evidence |
| Approximately 10 GB uncompressed as guidance, not a hard cutoff | Measure and report actual selected data volume; justify scope |
| Contribution distinct from existing public analyses | Review prior work and agree a defensible contribution |
| Meaningful, sustained Git collaboration | Issues, substantive contributions, reviews, and integration history |
| Proposal, code, presentation with demo, and report | Track each deliverable and its evidence |
| Report system diagram and detailed table structures | Maintain [architecture](ARCHITECTURE.md) and approved [contracts](CONTRACTS.md), then include them in the report |
| Meaningful, similarly sized contributions by all members | Ownership, contribution evidence and sustained review/integration work |
| Thorough engineering/research-style report | Problem, requirements, specifications, results/conclusions, future work and references |

The guidelines allow batch and/or streaming; this team's later accepted scope commits to both. A local demonstration is permitted and need not cover every component. They also ask teams to notify the instructor if project direction changes. Notification/acknowledgement status for later scope changes is unknown; track it without treating the proposal as overriding accepted scope or claiming instructor approval.

Measured pilot sizes are recorded in [Start Here](START_HERE.md#size-and-remaining-work). Originality still requires prior-work review; a proposal or source review alone does not establish it.

## Ownership

| Team member | Primary responsibilities |
|---|---|
| Timothy Tran (Tim) | Ingestion and source manifest; Spark cleaning/schema normalization; data quality and common trip features; historical replay producer; Kafka configuration and Docker integration; Spark streaming ingestion and aggregation; development environment; CI; pipeline orchestration and integration |
| Kaushik Hariharan | Existing zone-hour demand aggregation/modeling responsibilities; demand-specific and lag feature definitions; training/inference consistency; demand training/evaluation; demand model scoring integration with streaming outputs; MLflow setup; FastAPI and model-serving integration |
| Tramy Nguyen | Fare-specific features; fare training/evaluation; Streamlit dashboard, refresh, and replay visualization; user setup documentation |
| Everyone | Tests and documentation for own components; logging own experiments; fixing compatibility issues originating in own components; code review, integration support, report, and presentation |

Tim's integration role does not make him responsible for implementing or repairing every teammate's component. Coordinate changes at shared boundaries before accepting revised contracts.

Timothy and Kaushik jointly define the streaming aggregation-to-scoring contract. Tim owns streaming ingestion/aggregation correctness; Kaushik owns demand feature semantics and scoring consistency. Each remains responsible for their own component, including compatibility fixes.

**Final-scope ownership notes (2026-12-03, from Git history on `main`):** the final full-span work (2023 source manifests, MLflow logging, the 14-month training job, the full-span API and dashboard, live prediction; PRs #4–#8) was committed by Kaushik. The earlier January/February foundations (ingestion, validation, hourly grids, delay pilot, Kafka replay prototype, Docker environment) arrived through Tim's PRs #2–#3, which also carried other members' components; per-component owners for that work are in [Start Here](START_HERE.md#earlier-history-januaryfebruary-2024-record). Streaming-scoring, replay-visualization and retraining responsibilities above apply only if that future work is resumed.

Existing owners continue to own demand/fare training, MLflow/FastAPI, dashboard, and pipeline integration respectively. Assign concrete worker/scheduler/persistence/authorization infrastructure ownership during design; this documentation does not silently assign or select new infrastructure.

## Milestone checkpoints

The initial pipeline Docker environment and synthetic smoke entry point are this implementation task's scope, under [D-008](DECISIONS.md#d-008--initial-raw-storage-and-pipeline-environment). This does not implement TLC ingestion, model training, CI, replay or serving. Initial raw storage and dictionary/schema distinctions are authoritative in [Contracts](CONTRACTS.md#source-manifest-and-coverage); runtime evidence is in [Status](STATUS.md).

The 2026-12-01 [initial acquisition implementation](worklogs/one-month-ingestion-implementation.md) extends that foundation with one official January file, receipts and safe reuse; it does not implement the remaining cleaning/model/streaming deliverables.

These are ordered review gates, not dated commitments. Track current progress in [Status](STATUS.md).

| Checkpoint | Review evidence | Coordination | Status 2026-12-03 |
|---|---|---|---|
| Scope and contract agreement | Verified assignment summary, originality review, subset/coverage, time/target/feature definitions | Everyone; component owners approve boundaries | Final scope recorded ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)); originality review still open |
| Reproducible subset pipeline | Provenance, unchanged raw files, cleaning/quality report, repeatable outputs, small checks | Tim with downstream owners | Verified on 14 months, including a clean Docker rerun from the staged raw inputs. [Reproduction](FINAL_RESULTS.md#12-reproduce) |
| Two evaluated models | Leakage review, chronological splits, baselines, metrics and MLflow run/artifact traceability | Kaushik and Tramy; Tim supports integration | Done ([Final results](FINAL_RESULTS.md)) |
| Candidate lifecycle | Shared scheduled/manual pipeline, eligible full windows, untouched final test/replay period, comparison/check records, manual activation with reload/rollback evidence | Model owners and API/UI/integration owners; execution infrastructure ownership TBD | Dropped; future work |
| Replay and streaming integration | Held-out replay through Kafka and Structured Streaming, aggregation-to-scoring contract, fixed-model inference and reset/recovery evidence | Tim and Kaushik; Tramy for visualization | January 2024 prototype only; future work for the final models |
| Integrated demonstration | Demand outputs and separate fare prediction through API/UI, replay visualization, repeatable Docker environment and lightweight CI | Owners of each component | Full-span API and dashboard verified locally; no replay view; CI not implemented |
| Submission readiness | Fresh-run evidence, limitations, report diagram/table structures, presentation/demo, collaboration record | Everyone | In progress: presentation 2026-12-03; report pending |

## Success criteria

- A documented, repeatable path from selected source files to both prediction tasks, with coverage and data quality evidence.
- Explicit temporal/feature contracts, training/inference consistency, chronological evaluation, and baseline comparisons; no performance threshold is claimed yet.
- Predictions and evaluation results demonstrable through the agreed API/UI workflow, with limitations stated.
- *(January prototype only; future work for the final models under D-014.)* Committed replay/streaming path integrated after batch/model foundations, with fixed-model demand inference and no future-information exposure.
- Traceable inputs, code, configuration, experiments, artifacts, and checks; reproducibility demonstrated at the agreed scale.
- *(Future work under D-014.)* Independent model lifecycle with background training, current-model availability, operator-only gated activation, verified loading, version-attributed predictions and rollback; see [Contracts](CONTRACTS.md#retraining-and-model-lifecycle).
- Deliverables address the verified assignment, originality contribution, and sustained team collaboration.

## Unresolved questions

1. Has the instructor been notified of direction changes as requested by the guidelines, and where is that evidence recorded? Sources are now available and reviewed; no notification or approval is claimed.
2. What prior work has been reviewed, and what distinct contribution will the team test?
3. Which small subset and eventual period/volume fit source coverage and available resources? *Answered by D-014: 2023-01 to 2024-02.*
4. What timezone, daylight-saving, missing-coverage, issue-time, lag, fare-target, and input-availability rules will be accepted? See [Contracts](CONTRACTS.md).
5. Which replay/time/event, state/recovery, aggregation-to-scoring, prediction retrieval, and dashboard refresh contracts fit the accepted flow? See [Contracts](CONTRACTS.md#historical-replay-and-streaming-contracts).
6. Which exact coverage/eligibility rules and reserved final test/replay dates, metrics, baselines, numerical thresholds and zone-level regression limits will the team adopt within the accepted lifecycle? Which worker, scheduler, job persistence, authorization, concurrency and reload mechanisms will implement it?

Record accepted choices in [Decisions](DECISIONS.md) and update the authoritative contract before dependent implementation.

## Proposed demo acceptance criteria — pending team review

The final demo follows the [run-sheet](DEMO_RUNSHEET.md). The replay criteria below apply only if full-span replay (future work) is resumed. They are proposed criteria, not accepted thresholds or successful checks:

- Events pass through Kafka and Spark Structured Streaming.
- Replay progress and observed pickup counts are visible.
- Demand forecasts update at defined simulated forecast times.
- Forecasts use only information available at their issue time.
- Forecasts and actual pickups are compared for matching target hours.
- The demo can be reset and reproduced.
- Updated inputs trigger scoring; numerical predictions are not guaranteed to change for every update.
