# January hourly demand targets

## Identity and starting state

- Dates: 2026-12-01 to 2026-12-02. Codex assisting Tim with the January aggregation handoff to Kaushik. No issue or PR supplied.
- Branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. The checkout already contains uncommitted ingestion notebook, v1 validation, zone reference, Docker, and documentation work. Preserve it.

## Plan and acceptance

1. Use the exact pinned January validation report and its sibling accepted Parquet. Verify the source, validation and lookup identities, accepted inventory and row count. Reproduce the validation batch in Docker if needed and record the actual selected report.
2. Build the geographic zone by NTZ hour grid for January. Use zero inside covered hours without recorded pickups and a null target for known gaps. Publish a separate identity-scoped Parquet and report with staged and published verification and immutable reuse.
3. Verify boundaries, geography, uniqueness, zero/missing and count reconciliation with fixtures and the real Docker input. Read the publication back and update the runbook, contract, status and team handoff.

## Milestones

- Located the pinned report and both of its accepted Parquet parts. Canonical raw/receipt and lookup/receipt are present. Local lookup, lookup receipt, raw receipt, and validation config hashes match the pinned report. Docker returned a missing Linux engine named pipe at preflight. Launched the installed Docker Desktop app to restore the engine while implementation proceeds.
- Added [zone_hourly.py](../../src/taxi_intelligence/features/zone_hourly.py) as a separate derived-data entry point. Keeping the module outside the validation processor directory preserves the existing processor's code-identity scope. The entry point verifies one batch and reuses Spark session, validation input, inventory and report-publication helpers. It derives NTZ hours directly from clock fields and compares staged and published readbacks against the Spark aggregation.
- Published one report-marked hourly batch from the pinned accepted input. The input was present, so no validation-batch substitution or reacquisition was needed.
- Recorded the authorized January semantics in [D-011](../DECISIONS.md#d-011--january-hourly-demand-targets) and the [contract](../CONTRACTS.md#january-hourly-demand-targets-v1). Updated the [runbook](../RUNBOOK.md#january-hourly-pickup-targets), [status](../STATUS.md#january-hourly-demand-targets---2026-12-02), and [handoff](../handoffs/demand-and-serving.md#verified-january-hourly-targets).

## Verification evidence

Docker 29.9.3, Python 3.12.10, Spark 3.5.6 with `local[2]` and eight production shuffle partitions, Java 17.0.15+6, 3 GiB container limit.

- `docker compose config --quiet` and `docker compose build pipeline` passed. Pipeline image `sha256:3dec1661b3cf6ff8d0fddf72c95e3d6b42f04ce75631fab57c14ae3fd7e60d33`.
- `docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -v` passed all 25 tests in 62.904 s. Three new fixtures tested half-open January/hour edges, repeated trip occurrences, zero versus null with known gaps, duplicate output keys, count mismatch, and rejection of out-of-period/non-geographic input. The NTZ fixture used a non-UTC Spark session and preserved source clocks. The suite emitted Spark/Python resource warnings and exited successfully.
- `docker compose run --rm -T pipeline python -m taxi_intelligence.features.zone_hourly` published the staged and verified real output. Spark independently read 2,952,588 accepted rows from the pinned report's accepted Parquet, and the published counts summed to 2,952,588. This agreed with the prior batch's recorded count. The output had 195,672 unique keys, 263 geographic zones, 744 hours, 119,463 covered zeros, 76,209 positives, and zero missing/null targets. Bounds were Jan 1 at 00:00 through Jan 31 at 23:00, inclusive of each hour start.
- A second fresh-container run of the same command returned `reused`. `docker compose run --rm -T pipeline python -m taxi_intelligence.features.zone_hourly --verify-only` returned `verified`. Host snapshots before and after these two commands matched for paths, file sizes, hashes, and modification times across the accepted batch, raw input/receipt, zone CSV/receipt, and hourly output/report.
- `docker compose run --rm -T pipeline python /app/data/_verification/january-demand-hourly/independent_readback.py` passed. This local diagnostic selected Parquet files only within the exact accepted and hourly directories. PyArrow independently floored the accepted NTZ timestamps, grouped every occurrence, and checked each published row against those counts. It confirmed the full key grid, observed counts and four physical columns and produced the handoff preview. The four hourly Parquet parts totaled 159,526 bytes.
- Ruff check and format check on the hourly module and fixture, `git diff --check`, and `git check-ignore` on the publication and diagnostics passed. A local documentation check resolved 99 relative links and anchors across six affected Markdown files. Diagnostics and snapshots are under ignored `data/_verification/january-demand-hourly/`.

Input report `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/report.json`, validation run `70461860-c10a-4f86-853f-1debd8923ac3`. Output report `data/demand/yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/report.json` selects the sibling `hourly/` Parquet. The [handoff](../handoffs/demand-and-serving.md#verified-january-hourly-targets) records exact paths, SHA-256 identities, schema, and preview.

## Decisions and assumptions

Use the January-only coverage interpretation and the [v1 validation contract](../VALIDATION.md). Intake of the verified monthly file supports coverage for this experiment. There were no documented intervals to mark as missing. The source can omit real pickups and supplies no arrival times. Use of historical weekly counts by the issue time is an evaluation assumption for Kaushik to record.

## Blockers and unresolved questions

The Docker Desktop startup restored Linux engine access. No Docker or source blocker remains for January. The alternate-report path for a missing pinned report was unnecessary for this run. Broader time/DST and source-latency semantics are open.

## Handoff and next step

Kaushik can evaluate the same-zone, same-hour-last-week baseline across the training/history, validation, and test dates in the [handoff](../handoffs/demand-and-serving.md#kaushik--demand-model-evaluation-and-serving). It defines the first week as lag history and how to record unavailable history. Implementation and evidence remain in the local working tree and data mount. No commit or push was made.
