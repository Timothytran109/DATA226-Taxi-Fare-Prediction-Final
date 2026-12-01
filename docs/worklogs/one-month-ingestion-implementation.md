# One-month ingestion implementation

- Date: 2026-12-01; task `one-month-ingestion-implementation`; no issue/PR supplied.
- Branch/commit: `tim/tlc-ingestion`, `76b0e3b6348eb143b524b57d0ccd2be465b3f999`.
- Owner: Codex assisting Tim's ingestion responsibility.
- Initial tree: existing Status/Runbook changes and untracked [verification log](one-month-ingestion-verification.md) from the earlier NOT IMPLEMENTED inspection; preserve these findings as history.

## Plan and acceptance

Read AGENTS/required context and prior verification. Add official January manifest, reusable streamed downloader/CLI, metadata receipt, no-overwrite concurrency/recovery policy and focused mocked tests. Update locks and narrow Docker config access. Rebuild and verify real acquisition/reuse/persistence/full-file Spark observations if Docker is reachable; otherwise record exact blocker without substituting host results. Preserve existing raw file, all records and unrelated work; no commits/pushes.

## Investigation milestone

- Context/code inspected; no ingestion implementation yet. Docker initially reports missing Desktop Linux engine pipe. Do not start or reconfigure Desktop automatically.
- Old file rehashed: 49,961,641 bytes, SHA-256 `c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510`. Do not adopt/move/delete it.
- Official TLC dataset page reviewed for January 2024 URL. Pin one Parquet metadata dependency; retain pip/hash-lock approach. Record implementation/check milestones and final evidence below.

## Changes and verification

### Implementation milestone

- Added January manifest version 1, reusable acquisition/CLI, generated receipt version 1 and read-only Spark inspector; registered `taxi-ingest`/`taxi-inspect` without modifying taxi-smoke. Added PyArrow 19.0.1 only (no mandatory runtime dependency closure beyond that); locks cover CPython 3.12 Linux x86_64/aarch64 and Windows x86_64 wheels from PyPI metadata.
- Downloader uses 1 MiB chunks, destination-local unique temporaries, fsync, metadata/hash checks, exclusive lock and no-replace hard-link publication. A complete matching file/receipt reuses without HTTP or receipt changes. Unverified files, mismatches, orphan receipts and locked destinations fail closed. Interrupted file/receipt publication requires operator review, not fabricated provenance.
- Added 18 fixture/mock tests and documented exact acquisition/inspection/recovery policies in [Ingestion](../INGESTION.md) and Runbook. Docker allowlist/COPY includes only the required manifest. D-009 records initial acquisition policy; streaming/retraining and raw-trip schema/cleaning choices remain untouched.

### Available verification milestone

- Official TLC page's January 2024 Yellow Taxi link resolves to the manifest's CloudFront URL; web tool binary-fetch limitation is not a dataset validation result. A direct host request for the HTML page returned HTTP 403; official link verification used the browser/search tool page instead. No old file adopted.
- Installed the pinned PyArrow package into the existing local virtual environment to run fixture tests. Host tests are not Docker proof. Initial tests exposed a PyArrow constructor file handle retained on invalid input on Windows; explicitly owning the input stream fixes cleanup. A crash-test mock compared expanded versus short Windows paths and was corrected to identify receipt publication by basename. All 18 focused tests now pass, including the added invalid retrieval-history check.
- Targeted Ruff lint/format checks pass; manifest JSON/package TOML and unchanged taxi-smoke registration checked. Current Markdown check passes (26 files, 191 relative links/anchors at this milestone). `git diff --check` passes.
- Actual Docker build-context export audited in OS temporary directory `C:/Users/ADMINI~1/AppData/Local/Temp/tlc-context-audit-0jpfx5y8`: 23 allowlisted files including one manifest, no datasets/receipts/credentials/tests/docs/Git/venv. Audit output is outside the repository and retained as temporary review evidence.
- Representative raw, receipt, lock, partial, verification-output and venv paths are ignored. Source manifest is not ignored and awaits normal review/commit; no tracked files over 10 MiB. Existing .gitignore, Compose mounts, build tooling lock and smoke code remain unchanged.
- Docker initially unavailable; user confirmed opening Desktop. Server then became reachable (29.9.3); Compose config passed and image rebuild started. The dependency download is still in progress; real acquisition/inspection have not yet run at this checkpoint.

### Docker and real-data verification - 2026-12-01

**Milestone verdict: PASS**, based on fresh acquisition, recorded provenance/integrity, complete-file observation and verified reuse, not file existence or synthetic smoke.

Commands actually run from repository root (PowerShell):

```powershell
docker compose config --quiet
docker compose build pipeline
docker compose run --rm -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -v
docker compose run --rm pipeline taxi-ingest
docker compose run --rm pipeline taxi-ingest
docker compose run --rm pipeline taxi-inspect --file /app/data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet --month 2024-01
docker compose run --rm pipeline taxi-ingest --manifest /app/configs/source-manifests/missing.json
```

- Build PASS. Initial dependency fetch took about 17 minutes; refreshed final source layer after all code fixes using cached dependencies (second build PASS). Final image identifier: `sha256:2ecf21b0b1a5ccfabf1ef6fdcb85def93ecb000dffe56180305c58246ff2db37`. Project installs/imports from site-packages and pip check passes. Manifest is readable in the non-root image, no whole source mount required.
- Docker fixture tests: **18/18 PASS** using installed package, temporary fixtures and mocked HTTP, no real TLC failure traffic. Targeted Ruff checks PASS. Host tests were supplementary, not a substitute for these Docker results.
- First acquisition: exit 0, `status: acquired`, HTTP 200, source/response URL `https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet`. Retrieval completion: **2026-12-01T08:25:01.610313+00:00**.
- HTTP metadata: Content-Length `49961641`, Content-Type `binary/octet-stream`, ETag `"d6ebae95a45f284994e283e2df97c06f-3"`, Last-Modified `Thu, 21 Mar 2024 15:35:44 GMT`, Date `Mon, 30 Nov 2026 18:49:42 GMT`. Cached/server Date is not used as retrieval time; ETag is not asserted to be a trusted checksum.
- Canonical host path: `data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet`; container path `/app/data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet`. **49,961,641 bytes**, SHA-256 **`c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510`**, **2,964,624 metadata rows**, **3 row groups**. Receipt: same path with `.receipt.json` suffix.
- Actual file facts independently rechecked against receipt: bytes/hash/footer/schema/HTTP length match. Metadata row count equals complete-file Spark count. Local hash identifies bytes, not independent authenticity proof.
- Second fresh container: exit 0, `status: reused`. File and receipt bytes/hash and modification times unchanged; original retrieval timestamp retained. Reuse code path opens no HTTP, independently asserted by tests whose opener fails if invoked. Exactly one final Parquet exists, no leftover `.part`/`.lock` files. No duplicate source copies generated by rerun.
- Separate fresh Spark container: exit 0; all 19 source columns decoded through non-null aggregates. Actual count **2,964,624**. Pickup minimum **2002-12-31 22:59:39**, maximum **2024-02-01 00:01:15**, null pickups **0**, pickups outside `[2024-01-01, 2024-02-01)` **18**. These quality observations are separate from acquisition pass/fail; no cleaning/filtering/deduplication/rewrite occurred.
- Timestamp interpretation: Arrow `timestamp[us]` without timezone; Spark observed `timestamp_ntz` for pickup/drop-off. Session UTC is for deterministic display, not a claim that raw timestamps are UTC or a chosen New York/DST modeling policy. Month comparisons use raw calendar values under this interpretation.
- Missing-manifest CLI invocation intentionally returned **exit 1** with an actionable ingestion-failure log and no raw mutation.
- Old file rechecked after acquisition/inspection: still 49,961,641 bytes and original SHA-256, byte-identical to the new copy, untouched in the misplaced tree. No receipt fabricated for it; provenance remains unverified.

Observed Arrow schema (all fields nullable; observations, not normalized contracts):

| Arrow type | Fields |
|---|---|
| int32 | VendorID, PULocationID, DOLocationID |
| int64 | passenger_count, RatecodeID, payment_type |
| timestamp[us] | tpep_pickup_datetime, tpep_dropoff_datetime |
| large_string | store_and_fwd_flag |
| double | trip_distance, fare_amount, extra, mta_tax, tip_amount, tolls_amount, improvement_surcharge, total_amount, congestion_surcharge, Airport_fee |

Spark maps these to integer/long/timestamp_ntz/string/double respectively. Preserve observed `Airport_fee` capitalization; dictionary entries do not silently normalize the file. Full schema and per-column non-null counts are retained in inspection evidence.

## Generated locations and cleanup

- Canonical raw file and sibling receipt above are retained as the milestone output, outside Git.
- Ignored `data/_verification/ingestion-2024-01/` retains `acquire.json`, `acquire.stdout.txt`, `acquire.stderr.txt`, `reuse.json`, `reuse.stderr.txt`, `inspection.json`, `inspection.stderr.txt`, `cli-failure.stderr.txt`. JSON records stdout summaries; stderr captures include container/Spark logs. No extra downloaded dataset in this directory.
- OS temporary context audit export location recorded above; contains allowlisted source/build metadata only, not raw data. Fixture test temporary directories clean themselves. Ordinary download/receipt temporaries and lock cleaned successfully. No broad cleanup or raw deletion.

## Handoff and limitations

Final checks: 26 nonempty UTF-8 Markdown files, 199 resolved relative links/anchors, whitespace/fence checks, targeted Ruff lint/format, manifest JSON/TOML and `git diff --check` all pass. Canonical/old hashes still match; no partials/locks remain. Raw/receipt/verification paths are ignored; no tracked file exceeds 10 MiB. Source manifest is outside ignore rules and awaits the team's normal review/commit. Branch/commit remain `tim/tlc-ingestion` at `76b0e3b6348eb143b524b57d0ccd2be465b3f999`; no commits or pushes.

Implementation complete and one-month acquisition milestone verified. Preserve the [earlier NOT IMPLEMENTED verdict](one-month-ingestion-verification.md) as historical; its dated follow-up links here. Existing Runbook/Status changes retained and extended, not discarded. No commits or pushes.

Limitations: no independent upstream checksum/signature; source-month label includes 18 pickup outliers. Metadata validation alone is not a full data-quality contract; the separate full-file scan succeeded for this file. Cooperative local lock/hard-link publication is not a distributed/power-loss transaction. Stale locks and file-without-receipt crash states need documented operator review; no automatic adoption/resume/removal. Other filesystems/platforms and other months remain unverified. Next work: agree cleaning/time/coverage rules from observations, then implement small-batch processing; do not infer those rules from this acquisition. Historical Kafka/streaming and quarterly retraining commitments remain unchanged and unimplemented by this task.
