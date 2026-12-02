# Ingestion results notebook

- Date: 2026-12-01; task `ingestion-results-notebook`; no issue/PR provided.
- Branch/commit: `tim/data-profiling`, `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`.
- Starting working tree: clean. Preserve unrelated work and raw files; no commits/pushes.
- Owner: Codex assisting the ingestion presentation task.

## Plan and acceptance

Read shared context, ingestion code/receipts/evidence and Docker setup. Create a presentation-ready, top-to-bottom notebook using reusable read-only Spark profiling and existing acquisition facts. Keep optional notebook dependencies in a separate locked image; production pipeline stays lean. Execute on actual data, inspect compact outputs/charts, verify both root/notebooks path discovery and unchanged raw/receipt hashes, then document rerun instructions and checks.

## Investigation

Required context and ingestion implementation/verification notes read. Canonical data/receipt and recorded acquisition/reuse/inspection JSON are present. Docker 29.9.3 is reachable. No notebook/plotting packages currently installed in the local environment. Existing Spark inspection uses UTC session plus timestamp_ntz inference without source timezone conversion. Reuse it; do not download, adopt or clean data. Historical numbers are comparison evidence, not computed constants.

## Changes and verification

### Implementation milestone

- Added [01_ingestion_results.ipynb](../../notebooks/01_ingestion_results.ipynb): 20 cells, 10 executed code cells, compact styled tables, five-trip preview and two embedded PNG charts (~133 KB total notebook). Source/provenance, byte identity and receipt retrieval data are separate from this run's file observations and from recorded acquisition/reuse/inspection JSON. Missing files/dependencies fail explicitly; historical evidence missing on another machine is labelled unavailable.
- Reused `file_facts`, `load_manifest` and `inspect_file`; factored the existing Spark builder into `create_spark_session` and allowed caller-owned sessions. CLI/default ownership behavior is preserved. Added reusable `profile.py` for bounded daily/histogram/preview results; all full-file computations stay in Spark, with no full dataset collection/cache or raw writes.
- Added the optional Dockerfile/Compose environment, direct notebook dependency pins and hash-checked full lock (45 dependencies resolved using pipeline Python/pip). Production pyproject/runtime/build locks, pipeline Dockerfile/Compose and acquisition code remain unchanged. Actual image probe confirms nbclient/nbformat/ipykernel/matplotlib are absent from the production image. Notebook tooling is installed only in the separate Linux amd64/Python 3.12 presentation image.
- Added execution helper that clears stale outputs before execution, fails on errors and retains actual current outputs/errors. Data/source manifests/helper are read-only mounts; only the notebook directory is writable. Package imports use installed code rather than host application source.
- Linked notebook/rerun instructions from README, notebooks README, Runbook and Status. No scope expansion into cleaning, feature engineering, models, streaming or retraining.

### Actual checks - 2026-12-01

Commands run from repository root (PowerShell):

```powershell
docker compose build pipeline
docker compose -f compose.notebook.yaml build
docker compose -f compose.notebook.yaml config --quiet
docker compose -f compose.notebook.yaml run --rm notebook
docker compose -f compose.notebook.yaml run --rm notebook python /workspace/pipelines/execute_notebook.py --cwd notebooks
docker compose run --rm -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -v
```

- Both image builds and optional pip check passed. Optional lock resolved with `pip install --dry-run --ignore-installed --report /app/artifacts/notebook-resolution.json` for the four direct pinned tools; no source data fetched. Resolution report remains in ignored artifacts; no host notebook dependencies installed.
- Top-to-bottom execution succeeded from both root (`/workspace`) and notebooks (`/workspace/notebooks`), with sequential execution counts 1–10, no error cells and two retained charts. Final root run also tested the updated stale-output-clearing helper. Final notebook 133,279 bytes at review.
- Computed from actual file: **2,964,624 rows**, **19 columns**, pickup range **2002-12-31 22:59:39** through **2024-02-01 00:01:15**, **0 null pickups**, **18 outside January**. UTC session display/NTZ interpretation retained; no timezone conversion or DST policy invented. Historical inspection is read as a comparison point, not used to supply computed counts.
- Per-column null table: passenger_count, RatecodeID, store_and_fwd_flag, congestion_surcharge and Airport_fee each have 140,162 nulls (4.73%); remaining source columns have zero SQL nulls. NaN/non-finite handling is explicit for distance plots, separate from SQL NULL.
- Daily chart: **2,964,606 within-January pickups across 31 observed dates**. Daily total + out-of-month + null pickups reconciles to actual full count. No inferred zero-fill of missing coverage.
- Distance chart: **2,935,105** finite observations from 0 through 20 miles in forty 0.5-mile bins; **29,519** above 20 excluded for legibility, **0** negative and **0** null/non-finite. Included bins + exclusions reconcile to full count. Zero distances and exactly 20 miles are included; subset is for this chart only and includes all source dates.
- **19/19 tests passed** in the production pipeline container: 18 existing acquisition tests plus a Spark fixture covering chart boundaries (zero, 20, above limit, negative, NULL, NaN), date/null reconciliation, bounded preview and caller-session ownership. No actual TLC file used for failure cases. Standard Spark native-Hadoop/resource/deprecation warnings occurred; tests completed successfully. One intermediate notebook run logged Spark temporary-directory cleanup falling back to Java; final run completed without that warning and no raw impact.
- Initial lint caught misplaced month-boundary variables in the Spark refactor; fixed before final image/tests/notebook execution. Initial chart separators showed encoding substitution from PowerShell generation; changed to ASCII, linted/formatted and re-executed. No acceptance checks weakened.
- Extracted and visually inspected both final PNG charts; labels, counts, axes, bin limits and exclusions are legible/unclipped. Reviewed all compact HTML table values including schema, preview, 19-column nulls, daily counts, evidence association, comparison and preservation results. QA PNGs reside in OS temporary review directories, not tracked outputs.
- Targeted Ruff lint/format checks passed for source helpers, runner, new test and notebook. Notebook structure/sequential execution/error/image checks passed; Markdown/notebook relative links checked. `git diff --check` passed (only informational Windows line-ending normalization warnings). Current source/receipt match the recorded SHA-256; every run's before/after raw hash and receipt-byte assertions passed. Mounted data is read-only. No downloads or ingestion/reuse commands invoked by notebook.

## Handoff

Complete, with no execution blocker in the tested Windows Docker Desktop/Linux amd64 environment. Other architectures and interactive Jupyter server attachment are not claimed verified; the supported rerun path is documented headless execution. Review notebook without dependencies in the IDE, or build the optional image to rerun. Raw data and historical evidence remain local, not a shared service; missing historical JSON is reported rather than substituted for computed observations.

Generated/retained items: compact outputs embedded in the notebook; ignored `artifacts/notebook-resolution.json`; OS temporary chart QA images. No temporary dataset copies or rewritten source records. Existing raw/receipt/evidence files remain unchanged. Production dependency manifests and acquisition logic preserved. No commits/pushes. No new shared cleaning/modeling decisions needed for this bounded presentation task.
