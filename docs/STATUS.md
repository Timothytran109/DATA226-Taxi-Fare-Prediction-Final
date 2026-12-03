# Project status

## Full-span training run and final scope - 2026-12-03

**PASS.** The final models were trained on the 14-month dataset (2023-01 to 2024-02), using all of 2023 for training, January 2024 for validation and February 2024 for test. [Final results](FINAL_RESULTS.md) is the authoritative record of the dataset, metrics, leakage checks, tests and open issues; scope is recorded in [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models). The run executed outside Docker in a cloud workspace, and the Docker reproduction is still pending ([§12](FINAL_RESULTS.md#12-reproduce)).

| Area | State | Evidence |
|---|---|---|
| 14-month cleaning and quarantine | Verified; per-month counts recounted in Spark | [Final results §1](FINAL_RESULTS.md#1-dataset) |
| Demand (weekly and previous-hour baselines, linear regression, GBT) and fare (route median, linear regression) | Evaluated on validation and test; linear regression and route median served | [§3–§5](FINAL_RESULTS.md#3-fare-results) |
| Leakage boundaries | Verified from code and data | [§8](FINAL_RESULTS.md#8-leakage-check) |
| Full-span API and dashboard (Demand forecast, Live prediction, Fare estimate, Model scorecard) | Verified locally | [§12](FINAL_RESULTS.md#12-reproduce), [Demo run-sheet](DEMO_RUNSHEET.md) |
| MLflow | Two full-span runs logged from the saved report, in a local store | [§9](FINAL_RESULTS.md#9-mlflow) |
| Unit tests | 84 run, OK, in a Docker-equivalent environment | [§10](FINAL_RESULTS.md#10-tests) |
| Kafka replay, delay experiment | January 2024 prototype only; not run on the full-span models | [§11](FINAL_RESULTS.md#11-delay-experiment), [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models) |
| Retraining lifecycle | Dropped; future work | [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models) |

### Remaining work (final scope)

- Run the full-span training once through Docker on a teammate machine, with a raised memory limit, and record the result.
- Share the full-span artifacts with a checksummed bundle (none published yet).
- Address the open issues in [Final results §13](FINAL_RESULTS.md#13-open-issues): timezone-dependent fare tests, `/app`-only test paths, and GBT behaviour in busy zones.
- Future work, not commitments: replay of the full-span models through Kafka, scheduled/manual retraining.
- Added after the results report: a unit-test workflow (`.github/workflows/tests.yml`; its first GitHub run is unchecked) and a timezone-safe timestamp helper that fixes the two UTC-only fare tests. See the [follow-up worklog](worklogs/ci-and-stale-docs.md).

The sections below are earlier history. Their January/February 2024 results are not the final results.

## Current handoff - 2026-12-02

[Start Here](START_HERE.md#verified-research-record) indexes the verified January and February data, demand and fare comparisons, isolated replay, combined API, dashboard and MLflow outcomes. The completed route-and-time comparison lowered held-out February MAE from $3.0572 to $2.9077 on 857,912 trips. It awaits March confirmation and a new export and API review. Serving still uses the January route median. See the [publication worklog](worklogs/teammate-publication.md).

## Verified capabilities - 2026-12-02

| Area | State | Evidence |
|---|---|---|
| January and February acquisition and validation | Verified on real files | [January](worklogs/january-trip-validation.md), [February](worklogs/february-ingestion-validation-pilot.md) |
| Zone-hour demand grids, Jan and Feb | Verified | [January](worklogs/january-demand-hourly.md), [February](handoffs/demand-gbt.md#hourly-verification) |
| Matched delay scenarios, January | Verified; delays simulated | [simulator](worklogs/january-demand-delay-simulation.md) |
| January demand baseline and linear model | Evaluated; weekly baseline served | [baseline](handoffs/demand-baseline.md), [model](handoffs/demand-model.md) |
| February demand GBT | Evaluated offline; not served | [GBT](handoffs/demand-gbt.md) |
| January fare baseline, linear model and export | Evaluated; route median served | [baseline](handoffs/fare-baseline.md), [linear](handoffs/fare-model.md), [export](handoffs/fare-serving.md) |
| February route-and-time fare rule | Evaluated offline; deployment pending | [handoff](handoffs/fare-time-median.md) |
| CatBoost fare prototype | Stopped before test; no result; code not published | [stop record](handoffs/fare-catboost.md) |
| Combined FastAPI and two Streamlit pages | Verified locally on saved January artifacts | [API](handoffs/combined-api.md), [publication checks](worklogs/teammate-publication.md) |
| Kafka and Structured Streaming replay | One isolated January case | [replay](worklogs/january-kafka-replay.md) |
| MLflow | Four imported January runs; no logging during training | [import](handoffs/mlflow.md) |
| Broader replay, live dashboard retrieval, retraining lifecycle | Not implemented (future work) | [Remaining work](#remaining-work---2026-12-02-superseded) |

## January batch delay simulation - 2026-12-02

**PASS** in Docker. The complete, spread and concentrated scenarios each contain 44,184 matching zone-hour keys. Spread and concentrated each withheld 69,794 pickups, with equal budgets at all 168 issue hours. The requested budget was capped in eight hours. Readback verified restoration, unchanged labels and weekly history, and a separate scoring projection without evaluation targets. Kaushik's frozen-model and weekly fallback comparison is next. See the [team handoff](handoffs/demand-and-serving.md#tim--shared-inputs-experiment-and-replay) and [worklog](worklogs/january-demand-delay-simulation.md).

## January hourly demand targets - 2026-12-02

**PASS** in Docker. The published January grid has 195,672 unique zone-hour rows across 263 geographic zones and 744 source-clock hours. Readback found 119,463 covered zeros, 76,209 positive counts, and zero missing targets. The observed pickup sum and independently read accepted input count both equal 2,952,588. The verified monthly file supports input coverage for this historical experiment. The [team handoff](handoffs/demand-and-serving.md#verified-january-hourly-targets) identifies the publication and baseline evaluation step, and the [worklog](worklogs/january-demand-hourly.md) records verification.

## January pickup validation - 2026-12-01

**PASS** for the [v1 eligibility/preservation contract](VALIDATION.md): the actual Docker Spark batch read 2,964,624 source rows, published 2,952,588 accepted and 12,036 quarantined occurrences, and verified staged and published Parquet readback. Rejections: 18 pickups outside January and 12,018 non-geographic pickup zones (10,360 ID 264 Unknown; 1,658 ID 265 Outside of NYC); missing pickup timestamps/locations and unmapped locations were zero. Reasons may overlap by contract; these actual reason totals have no overlap. The official lookup has 265 unique keys, including 263 geographic zones.

All 19 original fields/types and duplicate occurrences are preserved; six explicit metadata fields are added. Bidirectional source multiset checks, recomputed annotations, eligibility and count reconciliation passed. Accepted rows retain 58,822 zero-distance observations, 8 drop-offs before pickup, and unrelated nulls. These flags do not change eligibility. Raw and receipt preservation, immutable reuse and notebook checks are recorded in the [task worklog](worklogs/january-trip-validation.md). Generated outputs/report remain ignored local evidence. No hourly/features/model/streaming/retraining capability is established.

This supersedes only the pending January pickup-validation statements below. Broader cleaning, prediction targets, timezone/DST interpretation and downstream contracts remain unresolved; New York local time is proposed, not verified.

## Ingestion results presentation - 2026-12-01

The [executed notebook](../notebooks/01_ingestion_results.ipynb) presents current canonical-file provenance/integrity, full-file rows/schema/nulls/timestamp coverage, five-trip preview, January daily counts and a bounded distance histogram. Docker execution from both root and notebooks working directories succeeded. Historical acquisition/reuse JSON is distinguished from this run's checks; raw and receipt bytes remain unchanged. Optional notebook/plotting dependencies are isolated from the pipeline image. See [notebook worklog](worklogs/ingestion-results-notebook.md) for exact commands and limitations. No cleaning/modeling/streaming/retraining behavior added.

## One-month ingestion implementation - 2026-12-01

**PASS** for the initial January 2024 acquisition milestone: final-source Docker build and 18 mocked tests passed; installed `taxi-ingest` acquired a fresh official copy, a second fresh container verified reuse without HTTP or changing bytes/receipt/mtimes, and a separate Spark container decoded all 19 columns. Receipt/footer/Spark counts agree. Exact bytes, hash, retrieval metadata, timestamp observations, generated locations and limitations are in the [implementation worklog](worklogs/one-month-ingestion-implementation.md).

The canonical source has 2,964,624 rows; 18 pickups fall outside the intended month and none are null. Those observations did not fail the acquisition integrity criteria or themselves authorize cleaning. The later authorized January eligibility contract and verified processing are recorded above. The old misplaced copy remains unchanged and byte-identical, without retrospectively proven provenance. The 2026-11-30 NOT IMPLEMENTED result below remains historical. The current acquisition/receipt/reuse/recovery contract is in [Ingestion](INGESTION.md); broader quality/time/feature/cleaning rules remain unresolved. No features/models/Kafka/CI implemented here.

## One-month ingestion verification - 2026-11-30

**NOT IMPLEMENTED** on branch `tim/tlc-ingestion` at `76b0e3b6348eb143b524b57d0ccd2be465b3f999`. The ingestion package is empty; source manifests contain guidance only; no downloader/validation logic, acquisition receipt, ingestion command or focused tests exist. Synthetic Docker smoke success does not establish acquisition. The existing misplaced file is preserved and has no verified pipeline provenance. Per the verification task's Step 1 stop rule, no acquisition, Spark coverage scan or rerun checks were run. See the [verification worklog](worklogs/one-month-ingestion-verification.md) for actual local file identity, skipped checks and implementation handoff. Existing accepted scope and historical runtime evidence below remain unchanged.

Historical review record. Last reviewed on that date: 2026-11-29. Initial evidence is in the [documentation bootstrap](worklogs/documentation-bootstrap.md); documentation and unchanged empty source/pipeline/container/workflow scaffolding were reinspected for the [streaming scope update](worklogs/streaming-scope-update.md). No successful application run had been established at that date.

The [retraining design task](worklogs/retraining-design.md) reinspected those placeholders and recorded [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). Retraining, comparison, activation/reload, rollback and Model Management are accepted design only.

The [proposal reconciliation](worklogs/proposal-reconciliation.md) reviewed the now-available original proposal and guidelines on 2026-11-29. [Project](PROJECT.md#source-authority-and-proposal-differences) records source roles and differences; [D-007](DECISIONS.md#d-007--original-proposal-and-current-scope-authority) preserves later accepted scope. No runtime capability changed.

## Remaining work - 2026-12-02 (superseded)

Superseded on 2026-12-03 by [Remaining work (final scope)](#remaining-work-final-scope) and [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models); the retraining lifecycle below is now future work. Original text:

Broader backfill, New York clock and DST interpretation, live dashboard retrieval from replay, CI, and the full retraining lifecycle remain pending. The accepted lifecycle includes 12-month rolling training, quarterly and manual requests, evaluated promotion, verified consumer reload and rollback. Neither the February demand candidate nor the completed replacement fare rule is activated by this handoff. See [Start Here](START_HERE.md#size-and-remaining-work) for ownership and [Contracts](CONTRACTS.md) for design boundaries.

## Initial pipeline verification - 2026-11-29

See [environment worklog](worklogs/pipeline-environment.md) for commands/results. Docker initially reported a missing Desktop Linux engine pipe, then became reachable without assistant reconfiguration. Compose config, image build, installed package/pip check, Python 3.12.10/Java 17.0.15+6/Spark 3.5.6, synthetic transformation, Parquet round trip and shutdown passed. Runtime used non-root UID 10001 and verified write access in both mounts. Two repeat runs, fresh-container persistence, actual Docker context exclusion audit and nonzero failure-path checks all passed as recorded in the task log; these do not implement ingestion, CI, models or services.
