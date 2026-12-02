# Local data and provenance

NYC TLC Yellow Taxi records are the accepted source. Use the [TLC source reference](../README.md#data-source) as a starting point; no download or source verification was performed during documentation bootstrap. Develop on a small subset before expanding. Final period and validated coverage remain TBD. The initial raw layout is `data/raw/yellow/year=YYYY/month=MM/`, with no spaces around `=`; future ingestion must create directories automatically.

Keep these logical layers separate; the names describe roles and do not finalize cleaned/derived paths or formats:

- **Raw:** unchanged downloaded files, source coverage/integrity evidence, and relevant zone lookup/version.
- **Cleaned:** Spark-normalized records and quality/reconciliation evidence produced from raw inputs.
- **Derived:** common/task features, zone-hour aggregates, chronological splits, and any prediction outputs needed by the accepted workflow.

Do not overwrite raw inputs. Define output write/rerun behavior before generating cleaned or derived data. Record where each output came from and which configuration/code produced it.

Versioned source manifests belong in [configs/source-manifests/](../configs/source-manifests/README.md), outside ignored data; their format remains TBD. Its eventual contract must capture provenance, selected versus missing/partial coverage, checksums, acquisition evidence, observed schema, and lookup references; see [Contracts](../docs/CONTRACTS.md). Do not infer genuine zero pickups from missing files or invent a natural trip primary key.

Large downloaded/generated datasets must stay out of Git. Existing root ignore rules exclude contents of `data/` except this README; verify new storage locations remain ignored before staging. Share acquisition/provenance instructions and small appropriate test fixtures instead of data dumps. Do not store credentials or sensitive data in documentation or worklogs.

Acquisition, processing, and verification procedures are [pending in the runbook](../docs/RUNBOOK.md); container commands are documented separately from unimplemented TLC ingestion.

## Source definitions and local migration

The [Yellow Taxi dictionary](../docs/references/data_dictionary_trip_records_yellow.pdf), dated March 18, 2025, describes source field meanings. It is not an observed per-file schema or approval of cleaning rules, fare targets, inference inputs or timestamp semantics. Acquisition metadata and local checksums do not establish authenticity without trusted independent evidence.

Inspection found `data/raw/year=2024/month=01/yellow_tripdata_2024-01.parquet` (49,961,641 bytes). It is nonempty and was preserved, not moved or validated. No empty misplaced directory was identified for safe normalization. Existence does not prove valid TLC data or complete coverage.

Migration plan: establish provenance/hash, inspect readability/schema/month coverage in the ingestion task, check destination collisions, then migrate verified bytes to `data/raw/yellow/year=2024/month=01/` with before/after hash and manifest evidence. Do not overwrite destinations or blindly delete the original.

## Container storage

Compose binds each teammate's local `data/` to `/app/data` and `artifacts/` to `/app/artifacts`. This is persistent local storage, not a shared data service. The synthetic check overwrites only `/app/data/_smoke/pipeline.parquet`; it never touches raw inputs. See [Runbook](../docs/RUNBOOK.md#initial-pipeline-container) for commands and permissions.

## January acquisition follow-up - 2026-12-01

A fresh canonical January 2024 file was acquired and verified through Docker; the original misplaced file remains unchanged. Their SHA-256 hashes match. This establishes byte equality, not original-copy provenance. See [implementation evidence](../docs/worklogs/one-month-ingestion-implementation.md) and [ingestion/receipt/recovery policy](../docs/INGESTION.md). The earlier migration plan remains historical; no old-copy move/deletion or adoption was performed. At that task's time other months and processing were pending; January and February processing are now verified (below). Acquisition integrity does not imply every pickup timestamp lies in the filename's month.

## January validation outputs

The official zone CSV/receipt are stored under `data/reference/taxi_zones/`. Versioned accepted/quarantine Parquet and reports live under `data/processed/yellow/year=2024/month=01/v1/batch=<identity-prefix>/`. Select a specific batch through its report/identity; never combine all batch directories as one table, because deliberate code/contract changes can produce separate versions of the same source. No published batch is appended/overwritten. See [Validation](../docs/VALIDATION.md) and [Runbook](../docs/RUNBOOK.md#january-trip-validation-and-processing). All generated files remain ignored; raw trips/receipts are preserved.

See [Start Here](../docs/START_HERE.md) for measured January and February sizes and the [verified bundle procedure](../docs/RUNBOOK.md#verified-artifact-bundle) for the ignored artifact lineage.
