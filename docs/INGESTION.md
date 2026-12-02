# Initial source acquisition contract

Implemented for one official Yellow Taxi January 2024 file. Acquisition and read-only observation do not approve cleaning or model inputs. See [Runbook](RUNBOOK.md#one-month-tlc-ingestion) and [implementation evidence](worklogs/one-month-ingestion-implementation.md).

## Manifest and dependency

Version-controlled [yellow-2024-01.json](../configs/source-manifests/yellow-2024-01.json) records manifest version 1, dataset, intended month, official source page, verification date, URL and repository-relative destination. The [official TLC page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) links January 2024 Yellow Taxi to the recorded CloudFront URL (verified 2026-12-01). No source-provided checksum is asserted.

The CLI checks version/required fields, HTTPS, month syntax and a destination under `data/`. `--data-root` replaces the `data/` prefix, preserving relative layout and rejecting traversal outside the chosen root. Canonical destination: `data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet`. Directories are created automatically. Only this manifest is copied read-only into the image, not the repository.

PyArrow 19.0.1 adds bounded-memory Parquet metadata/schema validation without mandatory additional runtime dependencies, retaining Python/Java/Spark pins. See official [installation](https://arrow.apache.org/docs/19.0/python/install.html) and [ParquetFile](https://arrow.apache.org/docs/19.0/python/generated/pyarrow.parquet.ParquetFile.html) references. Runtime locks include CPython 3.12 Linux x86_64/aarch64 and Windows x86_64 wheel hashes; other platforms require a deliberate lock update.

## Download and publication

`taxi-ingest` streams 1 MiB chunks into unique `.download-*.part` files beside the destination. Default socket-operation timeout is 30 seconds, with 3 attempts (1–5 accepted). Network/timeouts/interruption, truncated Content-Length and HTTP 408/429/500/502/503/504 retry with bounded exponential delays of 1/2/4 seconds. This is not a whole-job deadline; retries start from byte zero. Permanent HTTP errors and invalid Parquet fail without final publication.

Check Content-Length when supplied, fsync downloaded bytes, compute local SHA-256 and read Parquet metadata/schema. Write/fsync a temporary receipt. Publish with exclusive same-filesystem hard links: data first, receipt second, without replacing existing names. Filesystem hard-link support is required; unsupported publication fails explicitly. No data downloads during image build.

## Receipt and reuse

Generated receipt: `<filename>.receipt.json` beside the raw file, under ignored data. Receipt version 1 contains the source manifest, resolved local path, UTC retrieval-completion time, response URL/status and available Content-Length/Content-Type/ETag/Last-Modified/Date headers; actual bytes, local SHA-256, metadata rows/row groups and observed Arrow fields/types/nullability. It explicitly separates intended month from unassessed timestamp coverage. Local hashes identify bytes; HTTPS/source selection plus metadata are not independent source authenticity guarantees.

Rerun requires file and receipt, matching manifest/version/retrieval/HTTP records, and recomputed file facts. A verified match returns `status: reused` without HTTP or receipt/history changes; stdout records the reuse separately. Mismatches, orphan receipts and existing unreceipted files fail without overwrite or adoption. The misplaced old file remains separate and unverified even if its bytes match fresh acquisition.

## Lock, interruption and recovery

Exclusive `<filename>.lock` guards the entire operation. Competitors fail without disturbing it. Owner PID/start time is recorded. Normal success/failure cleans owned temporaries/lock only. This is a cooperative local-filesystem policy, not a distributed transaction or power-loss guarantee.

Process termination can leave a stale lock/partials; a crash between data and receipt publication leaves an unverified final file. Subsequent runs reject either condition. There is no automatic lock stealing, final deletion, resume or receipt fabrication. Identify/stop active containers first, preserve and inspect owner/state/evidence, then have the operator explicitly quarantine incomplete attempt files outside the canonical destination before fresh acquisition. Never delete raw data or fabricate/copy receipts to bypass checks. A separate `--data-root` permits diagnostic acquisition without disturbing incomplete evidence. Network-filesystem/power-loss recovery needs further validation.

## Read-only Spark observations

`taxi-inspect` forces every source column to be decoded using non-null counts, reports actual rows and pickup min/max/null/out-of-month counts, and never drops/deduplicates/rewrites records. UTC session configuration makes display deterministic; timestamp-without-timezone is inferred where Parquet marks no UTC adjustment. Inspection compares raw calendar values: it does not claim source times are UTC or approve a DST policy. Observations remain separate from acquisition metadata/integrity acceptance.

The February 2024 pilot uses the same acquisition receipt rules. See [Runbook](RUNBOOK.md#raw-data-reproduction) and the [February worklog](worklogs/february-ingestion-validation-pilot.md).
