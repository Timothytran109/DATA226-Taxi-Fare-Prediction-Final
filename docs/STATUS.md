# Project status

## One-month ingestion implementation - 2026-12-01

**PASS** for the initial January 2024 acquisition milestone: final-source Docker build and 18 mocked tests passed; installed `taxi-ingest` acquired a fresh official copy, a second fresh container verified reuse without HTTP or changing bytes/receipt/mtimes, and a separate Spark container decoded all 19 columns. Receipt/footer/Spark counts agree. Exact bytes, hash, retrieval metadata, timestamp observations, generated locations and limitations are in the [implementation worklog](worklogs/one-month-ingestion-implementation.md).

The canonical source has 2,964,624 rows; 18 pickups fall outside the intended month and none are null. Those observations do not fail the acquisition integrity criteria or authorize cleaning. The old misplaced copy remains unchanged and byte-identical, without retrospectively proven provenance. The 2026-11-30 NOT IMPLEMENTED result below remains historical. The current acquisition/receipt/reuse/recovery contract is in [Ingestion](INGESTION.md); broader quality/time/feature/cleaning rules remain unresolved. No cleaning/features/models/Kafka/CI implemented here.

## One-month ingestion verification - 2026-11-30

**NOT IMPLEMENTED** on branch `tim/tlc-ingestion` at `76b0e3b6348eb143b524b57d0ccd2be465b3f999`. The ingestion package is empty; source manifests contain guidance only; no downloader/validation logic, acquisition receipt, ingestion command or focused tests exist. Synthetic Docker smoke success does not establish acquisition. The existing misplaced file is preserved and has no verified pipeline provenance. Per the verification task's Step 1 stop rule, no acquisition, Spark coverage scan or rerun checks were run. See the [verification worklog](worklogs/one-month-ingestion-verification.md) for actual local file identity, skipped checks and implementation handoff. Existing accepted scope and historical runtime evidence below remain unchanged.

Last reviewed: 2026-11-29. Initial evidence is in the [documentation bootstrap](worklogs/documentation-bootstrap.md); documentation and unchanged empty source/pipeline/container/workflow scaffolding were reinspected for the [streaming scope update](worklogs/streaming-scope-update.md). No successful application run is established.

The [retraining design task](worklogs/retraining-design.md) reinspected those placeholders and recorded [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). Retraining, comparison, activation/reload, rollback and Model Management are accepted design only.

The [proposal reconciliation](worklogs/proposal-reconciliation.md) reviewed the now-available original proposal and guidelines on 2026-11-29. [Project](PROJECT.md#source-authority-and-proposal-differences) records source roles and differences; [D-007](DECISIONS.md#d-007--original-proposal-and-current-scope-authority) preserves later accepted scope. No runtime capability changed.

## Completed setup versus working capabilities

Repository scaffolding is **user-reported completed work**. Local inspection confirms the folders/files below exist; existence does not establish a working implementation. At inspection, only `.gitignore` and `README.md` were tracked; the remaining scaffold was untracked. Documentation added here remains local until the team reviews, commits, and pushes it.

| Area | Locally observed | Capability / verification status |
|---|---|---|
| Shared documentation | Requested Markdown populated by this task | Documentation checks recorded in the worklog; no runtime capability implied |
| Source package | Installed smoke, manifest-driven acquisition/receipt CLI and read-only Spark inspection | January acquisition/reuse/inspection verified; no cleaning, training, API or UI implemented |
| Tests | Unit, integration, fixture directories with placeholders | No executable tests found; no application tests run |
| Pipeline environment | Dockerfile, Compose pipeline service, build allowlist, pinned package/locks, `taxi-smoke`; empty `.env.example` | Image build and synthetic smoke verified; application pipelines remain pending |
| Python tooling | Packaging metadata, runtime/build locks and preserved Ruff settings | Installed package and pip check passed in image build; targeted Ruff check/format passed |
| CI | `.github/workflows/.gitkeep` | No workflow implemented or verified |
| Kafka/replay/streaming/scoring | No executable replay producer, Kafka definitions, streaming job, or scoring integration found | Committed deliverables; unimplemented and unverified |
| Replay dashboard | Dashboard package remains an empty placeholder | Refresh, progress/count visualization and forecast comparison unimplemented and unverified |
| Retraining/model management | No training pipeline, scheduler, worker, job records, comparison checks, operator controls or version-loading code found | Scheduled/manual candidates, independent activation, verified reload and rollback unimplemented/unverified; no candidate/artifacts/check results claimed |
| Local data/artifacts | Fresh canonical January file/receipt and verification evidence; old copy and smoke output preserved | One-file integrity/readability/provenance recorded; actual timestamp outliers observed. Local hash is not independent authenticity proof. |
| Reference sources | `docs/references/project-proposal.pdf` and `project-guidelines.pdf` now present | Both complete PDFs reviewed; original proposal is historical, current accepted scope unchanged. Source evidence is not working-system evidence. |
| Ignore rules | Existing `.gitignore` excludes local data/artifacts except their README files, plus MLflow/local environment outputs | Rules inspected; representative paths checked as documented in the worklog |

## Planned work

The full target workflow is in [Architecture](ARCHITECTURE.md); [Project](PROJECT.md) owns scope, team responsibilities, success criteria, and checkpoint definitions. Spark product batch jobs, MLflow tracking, Kafka historical replay, Spark Structured Streaming, fixed-model demand scoring, FastAPI, Streamlit refresh/replay views and CI remain unimplemented. Initial Docker environment and synthetic execution are implemented separately. [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming) supersedes the old stretch designation. Batch-first is implementation order. No validated TLC coverage, evaluation result, successful model run, full-data job, replay, scoring or application service startup has been verified.

## Dependencies and blockers

- Documentation is not blocked. Guidelines/proposal source review is complete; instructor direction-change notification evidence, originality review and technical design questions remain open.
- Data implementation depends on selected source files, timezone/daylight-saving handling, coverage and quality rules, and approved dataset contracts.
- Modeling depends on target/feature availability, chronological split policy, baselines, and metrics.
- Retraining depends on the accepted [lifecycle contract](CONTRACTS.md#retraining-and-model-lifecycle): complete eligible windows, both versions' clean evaluation lineage, reserved final test/replay dates, and agreed numerical/zone checks. Worker/scheduler/job persistence, authorization, concurrency/recovery, version loading/confirmation and rollback mechanisms remain TBD.
- Streaming depends on unresolved event identity/schema, simulated-time availability/ordering, event-time/window/late-event policies, lag context, and reset/recovery contracts.
- Scoring and serving depend on the jointly defined aggregation-to-scoring interface, fixed model/runtime handoff, prediction storage/retrieval, and dashboard refresh/API boundaries. See [Contracts](CONTRACTS.md#historical-replay-and-streaming-contracts).
- No processing failure or external service outage has been observed; these are pending decisions and unimplemented work, not failed execution evidence.

## Next milestones

1. Use the verified assignment summary, review prior work, record instructor direction-change notification evidence, and settle originality and initial subset/contract questions. Preserve accepted streaming/retraining scope.
2. Implement and verify a small acquisition/cleaning path with provenance, quality reconciliation, and rerun behavior.
3. Build both task datasets and baseline evaluations; establish MLflow tracking and fixed-model/preprocessing handoff.
4. Integrate held-out Kafka replay, Spark Structured Streaming aggregation/features, fixed-model demand scoring, and reproducible reset/recovery.
5. Integrate demand output retrieval and separate interactive fare prediction with FastAPI and Streamlit, Docker execution, and CI. Review the [proposed demo criteria](PROJECT.md#proposed-demo-acceptance-criteria--pending-team-review) before treating them as acceptance checks.
6. Implement the separate scheduled/manual candidate lifecycle and Model Management page, then verify current-model availability, same-model concurrency prevention, evaluation gates, authorized manual activation, actual consumer reload, prediction attribution and rollback. This is an implementation checkpoint, not evidence these controls exist.

Retraining implementation issue recommendations are in the [retraining handoff](worklogs/retraining-design.md); replay implementation recommendations remain in the [scope-update handoff](worklogs/streaming-scope-update.md). Prior logs remain historical task records. Update this status with evidence links as components become implemented and then verified; do not promote a plan based on file presence alone.

## Initial pipeline verification - 2026-11-29

See [environment worklog](worklogs/pipeline-environment.md) for commands/results. Docker initially reported a missing Desktop Linux engine pipe, then became reachable without assistant reconfiguration. Compose config, image build, installed package/pip check, Python 3.12.10/Java 17.0.15+6/Spark 3.5.6, synthetic transformation, Parquet round trip and shutdown passed. Runtime used non-root UID 10001 and verified write access in both mounts. Two repeat runs, fresh-container persistence, actual Docker context exclusion audit and nonzero failure-path checks all passed as recorded in the task log; these do not implement ingestion, CI, models or services.
