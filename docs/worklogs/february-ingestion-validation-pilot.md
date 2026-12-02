# February 2024 ingestion and trip-validation pilot

## Identity and starting state

- Date: 2026-12-02. Codex assisting Tim with the one-month ingestion and validation extension. No issue or PR supplied.
- Branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. The working tree already includes ingestion, validation, demand, fare, and dashboard work. Preserve unrelated changes.

## Plan and acceptance criteria

1. Select the official February Yellow Taxi manifest and a separately identified v1 validation contract with `[2024-02-01, 2024-03-01)` NTZ pickup bounds. Keep January's contract and default commands.
2. Acquire February once in Docker. Compare the Arrow field schema, physical Parquet schema, and Spark schema with the verified January input before full validation. Stop before applying any new rule if the schemas need a cleaning decision.
3. Verify leap day, month boundaries, zone eligibility, row and null preservation, and quality flags with fixtures. Run the real publication and readback, reconcile raw/accepted/quarantine counts, measure coverage and file size, and check immutable acquisition and processing reuse.
4. Compare January snapshots and exercise existing January acquisition and validation defaults against the pinned publication. Record exact commands, outputs, and blockers here.

## Investigation

- The [official TLC data page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) links the [February Yellow Taxi Parquet](https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-02.parquet). Docker 29.9.3 is reachable. No canonical February source was present at preflight.
- Acquisition already accepts an explicit manifest. The validation contract guard, default config selection, Spark job label, and batch path were January-specific. The processor hashes its Python sources, so a source-compatible edit would otherwise compute a different default January batch path.

## Milestones and changes

- Added the [February manifest](../../configs/source-manifests/yellow-2024-02.json) and [February validation contract](../../configs/contracts/yellow-february-v1.json), and included both in the Docker image allowlist. The February contract differs from January only in ID and pickup bounds. The month check rejects a manifest that disagrees with the selected contract before reading data. The shared Spark routing, preservation, lookup and publication logic applies to both months.
- Added `--month 2024-02` to the batch CLI. The January default keeps the existing contract and selects its prior publication only when the exact prior processor fingerprint and all current input/runtime identity fields resolve to that batch. It then uses the full readback checks. The compatibility path only reuses an existing batch. New publications record the current processor fingerprint.
- Docker acquisition succeeded from the listed TLC URL with HTTP 200. February raw SHA-256 is `c76c43c18c6c6664080dd920baab4928988d5786a6b65980792ca7cd796f9f20`. The footer reports 3,007,526 rows in three ZSTD-compressed row groups. Raw file and sibling receipt are under `data/raw/yellow/year=2024/month=02/`.
- The pre-validation schema comparison found zero added, removed or changed fields. January and February have the same 19 field definitions, order and nullability in Arrow, identical physical Parquet column schema and Spark schema, and equal file-level Arrow metadata. Both pickup columns are physical `INT64` with microsecond timestamp logical annotation and `isAdjustedToUTC=false`, read as `timestamp_ntz` in Spark. The January Spark schema agreed with the pinned January report. No cleaning decision was needed.
- February's compressed Parquet file measures **50,349,284 bytes** on disk. The footer estimates **79,498,098 uncompressed column-chunk bytes** by summing `total_uncompressed_size` across all columns and row groups. This estimates the Parquet column data before compression, with Parquet encoding still applied. January measured 49,961,641 file bytes and 78,840,292 uncompressed column-chunk bytes by the same methods.
- The first fixture run caught a missing placeholder in the copied February configuration. Stopped this pilot's provisional validation while it was still staging, before any February batch was published. The interrupted Spark job failed with a Py4J error after the signal, and its staging directory and lock were cleaned. Restored the exact January placeholder list, rebuilt the image, and gated the final run on the corrected fixture.

## Verification evidence

Commands run from the repository root. Docker 29.9.3, Python 3.12.10, Spark 3.5.6, Java 17.0.15+6, `local[2]`, and 3 GiB per pipeline container. The corrected pipeline image is `sha256:066027383bc230b4934c32cd0d3b1c388ff8aee69e96ce7de6b33fce07062819`.

- `docker compose config --quiet` and `docker compose build pipeline` passed.
- `docker compose run --rm -T pipeline taxi-ingest --manifest /app/configs/source-manifests/yellow-2024-02.json` returned `acquired`, then `reused` in a fresh container. `docker compose run --rm -T pipeline taxi-ingest` selected January and returned `reused`. `docker compose run --rm -T pipeline python -m taxi_intelligence.processing.zones` verified and reused the published zone CSV and receipt.
- `docker compose run --rm -T pipeline python /app/data/_verification/february-ingestion-validation-pilot/audit.py schema` passed both metadata and Spark comparisons before validation. The mounted local audit and its output are under the ignored February diagnostics folder.
- `docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p "test_ingestion*.py" -v` passed 19 existing ingestion and profiling tests. The correction changed only the February validation configuration.
- `docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p "*validation.py" -v` passed all five tests on the corrected image in 73.704 s. The February fixture used a non-UTC Spark session and verified the exact start, a pickup immediately before it, both ends of Feb 29, and a pickup exactly at March 1. It also checked the unchanged geography, overlap and flag rules, duplicate occurrence preservation, and retention of unrelated nulls. The existing January fixtures verified publication, reuse, and refusal of an incomplete batch.
- `docker compose run --rm -T pipeline python -m taxi_intelligence.processing.batch --month 2024-02` returned `published`. Staged and published Spark readback verified the original field types, both directions of the original-row multiset comparison, independently recomputed annotations, eligibility, reconciliation, and raw/receipt preservation.
- `docker compose run --rm -T pipeline python /app/data/_verification/february-ingestion-validation-pilot/audit.py output --report /app/data/processed/yellow/year=2024/month=02/v1/batch=524cf7ef7ead9693d266e5f4/report.json` passed a fresh-container audit. It read the exact accepted and quarantine directories, verified the output inventory and schema, recalculated counts, reasons and pickup bounds, and cross-checked the raw footer count. The readback output includes the observed count for each day.
- A fresh container repeated `docker compose run --rm -T pipeline python -m taxi_intelligence.processing.batch --month 2024-02` and returned `reused` for the original February report after full readback.
- The default `docker compose run --rm -T pipeline python -m taxi_intelligence.processing.batch` returned `reused` for January's pinned `batch=8e64286012e892812aeae741` after full readback. Host snapshots matched SHA-256 hashes, sizes and modification times for both January batches, the January raw file and receipt, and the shared zone reference and receipt. The February raw file and receipt and the published February files also matched their before/after snapshots. Neither month has a leftover pilot staging directory or lock.
- Targeted Ruff lint and format checks and `git diff --check` passed. Git ignores the generated data and local diagnostics. Other work continued in the checkout, including demand and fare code, and was outside this pilot's edits.

### February publication

- Raw source `data/raw/yellow/year=2024/month=02/yellow_tripdata_2024-02.parquet`. The sibling receipt has SHA-256 `14a651d1f68d56bba8c087d2a43ca64a7a59ac47eb26777a341382f182b06772`.
- Validation report `data/processed/yellow/year=2024/month=02/v1/batch=524cf7ef7ead9693d266e5f4/report.json`, run `7df6ed7f-e197-43f9-8ba9-9b2d4c3ed34f`, SHA-256 `0852577d984348d57c06150c3172bea5d7cd94373a95607726489deda0040679`. The sibling `accepted/` and `quarantine/` contain the original 19 fields and six validation metadata fields.
- Lookup SHA-256 `1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed`, matching January's reference with 265 unique keys, 263 of them geographic.
- The report reconciles **3,007,526 input = 2,996,418 accepted + 11,108 quarantined**. It records 15 outside-month reasons and 11,094 non-geographic pickup reasons (9,661 at ID 264 and 1,433 at ID 265). One row has both reasons. Null pickup, missing zone and unmapped zone reasons are all zero.
- The raw pickup range was `2008-12-31 22:52:49` through `2024-03-01 00:01:37`. All 13 pickups before February 1 and the two after March 1 00:00:00 were quarantined. One pickup exactly at February 1 00:00:00 was accepted. The file contained no pickup exactly at the exclusive March 1 boundary, which the fixture exercised.
- Accepted pickups span `2024-02-01 00:00:00` through `2024-02-29 23:59:58`, with observed records on all 29 dates. Feb 29 had 129,890 raw rows, of which 129,399 were accepted and 491 quarantined. Observed dates establish coverage of this file, with real-world reporting completeness outside the pilot.
- On-disk Parquet part sizes total 61,587,554 bytes for accepted and 300,121 bytes for quarantine.
- Flags on accepted rows include 66,775 zero distances and seven drop-offs before pickup. Other quality flag counts are zero. The accepted data retains 185,431 nulls in each of `passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, and `Airport_fee`. The original-field multiset check verifies values and duplicate occurrences.

## Decisions and assumptions

Reuse the [January v1 rules](../VALIDATION.md) for geography, quality flags and preservation, under a separate February ID and month bounds. Preserve the exact January data and code-identity lineage on reuse. Require the existing full verification for any compatible January publication the default CLI selects. This pilot checks local reproducibility across two months.

## Blockers and handoff

February acquisition, validation, readback and reruns are verified. There are no remaining blockers for this pilot. The output and checks remain in the local data mount, and this worklog is the handoff. No commit or push was made.
