# Runbook

## Full-span models (final)

These commands run the final models ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)); results and checks are in [Final results](FINAL_RESULTS.md). They use macOS/Linux shell syntax; on Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe` and set `$env:PYTHONPATH = 'src'`. Run everything from the repository root on `main`.

### Environments

```bash
python3.12 -m venv .venv         && .venv/bin/python         -m pip install --require-hashes -r requirements/api.lock
python3.12 -m venv .venv-ui      && .venv-ui/bin/python      -m pip install --require-hashes -r requirements/ui.lock
python3.12 -m venv .venv-mlflow  && .venv-mlflow/bin/python  -m pip install --require-hashes -r requirements/mlflow.lock
```

`requirements/mlflow.lock` marks `pywin32` and `waitress` as Windows-only and adds `gunicorn` for macOS/Linux (PR #7), so the same file installs on all three. Verified on macOS and Linux on 2026-12-03.

### Inputs and artifacts

- Raw: `data/tlc/yellow/yellow_tripdata_YYYY-MM.parquet` for 2023-01 through 2024-02 (14 files) and `data/reference/taxi_zones/taxi_zone_lookup.csv`; zone contract `configs/contracts/yellow-january-v1.json`.
- The original `artifacts/fullspan-2023/` contains 93 files totalling 6,212,215 bytes. Its `report.json` SHA-256 is `6bce3d51024ae1fd6cc991e0e47d644b9851a4cf10778f8b9a6f1860e31c859c`.
- The clean Docker rerun produced `artifacts/fullspan-2023-verified-demo.zip` locally. The Git-ignored ZIP contains the regenerated models and predictions, `demand/live-model.json`, zone lookup, raw-input hashes, and a `SHA256SUMS` file for the archive contents. Share it with its sibling `.sha256` file. The [older verified bundle](#verified-artifact-bundle) contains the January/February 2024 pilot artifacts.

To verify the demo archive on macOS, place both archive files at the root of a clean checkout and run these commands before starting the API and dashboard:

```bash
shasum -a 256 -c fullspan-2023-verified-demo.zip.sha256
unzip -n fullspan-2023-verified-demo.zip
shasum -a 256 -c SHA256SUMS
```

### Rebuild from raw in Docker

Use the 14 raw files and zone lookup listed above. The committed [TLC source manifests](../configs/source-manifests/) name the monthly URLs. The acquisition CLI writes them under `data/raw/yellow/year=YYYY/month=MM/`. Stage the Parquet files under `data/tlc/yellow/` for full-span training. The original Linux run took 380.4 seconds. [Final results §12](FINAL_RESULTS.md#12-reproduce)

The following commands use a clean snapshot of the committed code and write artifacts to a separate directory. Use a Docker VM with enough RAM for a 7 GiB container. The container runs as the image's built-in Linux user. The commands grant that user access to the staged inputs and output directories. Build the image with `docker compose build pipeline` if it is unavailable locally.

```bash
set -eu
repro_dir=$(mktemp -d "$PWD/artifacts/.fullspan-repro.XXXXXX")
git archive HEAD | tar -x -C "$repro_dir"
mkdir -p "$repro_dir/data/tlc" "$repro_dir/data/reference" "$repro_dir/artifacts/fullspan-2023"
cp -R data/tlc/yellow "$repro_dir/data/tlc/"
cp -R data/reference/taxi_zones "$repro_dir/data/reference/"
chmod -R a+rX "$repro_dir/data/tlc" "$repro_dir/data/reference"
chmod a+rwx "$repro_dir/data" "$repro_dir/artifacts/fullspan-2023"
printf '%s\n' 'numpy==2.5.5 --hash=sha256:704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507 --hash=sha256:a0750f2156d53446caca85663d0b65d67214e1664b9050454a731ea1418d176a' \
  > "$repro_dir/requirements.fullspan-repro.lock"

docker run --rm --cpus 2 --memory 7g --shm-size 256m \
  --env TZ=UTC --env SPARK_DRIVER_MEMORY=3g \
  --env PYTHONPATH=/app/task-src:/tmp/fullspan-deps \
  --mount "type=bind,source=$repro_dir/src,target=/app/task-src,readonly" \
  --mount "type=bind,source=$repro_dir/configs,target=/app/configs,readonly" \
  --mount "type=bind,source=$repro_dir/data,target=/app/data" \
  --mount "type=bind,source=$repro_dir/artifacts,target=/app/artifacts" \
  --mount "type=bind,source=$repro_dir/requirements.fullspan-repro.lock,target=/app/requirements.fullspan-repro.lock,readonly" \
  data-226-final-project-pipeline sh -eu -c '
    python -m pip install --no-cache-dir --require-hashes --target /tmp/fullspan-deps -r /app/requirements.fullspan-repro.lock
    python -m taxi_intelligence.models.fullspan_train
    python -m taxi_intelligence.models.export_live_demand
  '
```

Compare the regenerated report in `$repro_dir/artifacts/fullspan-2023/` with the recorded counts, chronological splits and MAE/RMSE in [Final results](FINAL_RESULTS.md). The exporter verifies 378,720 saved demand predictions within 10⁻⁶ before writing `demand/live-model.json`. When comparing reports from separate runs, use their metrics and counts. Each report records its own creation time and runtime.

To exercise the rebuilt demo, point `TAXI_FULLSPAN_ARTIFACTS` at `$repro_dir/artifacts/fullspan-2023` and `TAXI_ZONE_LOOKUP_PATH` at `$repro_dir/data/reference/taxi_zones/taxi_zone_lookup.csv` when launching the API below. For a separate MLflow store, run the MLflow logging command with `--artifacts "$repro_dir/artifacts/fullspan-2023"` and `MLFLOW_TRACKING_URI="sqlite:///$repro_dir/mlflow.db"` from inside the isolated directory, using the absolute path to the MLflow virtual environment.

### Log to MLflow (no retraining)

```bash
PYTHONPATH=src .venv-mlflow/bin/python -m taxi_intelligence.experiments.fullspan_mlflow
.venv-mlflow/bin/mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5001
```

This creates the two runs in experiment `DATA 226 full-span training (2023 -> 2024)` ([§9](FINAL_RESULTS.md#9-mlflow)). Port 5001 avoids macOS AirPlay Receiver on 5000.

### Start the API and dashboard

Start the API first, in its own terminal:

```bash
PYTHONPATH=src .venv/bin/python -m taxi_intelligence.serving.fullspan_app
```

Then the dashboard, in a second terminal:

```bash
TAXI_FULLSPAN_API_BASE_URL=http://127.0.0.1:8010 PYTHONPATH=src .venv-ui/bin/python \
  -m streamlit run src/taxi_intelligence/dashboard/fullspan_app.py --server.port 8503 --server.address 127.0.0.1
```

Open `http://127.0.0.1:8503` for the dashboard and `http://127.0.0.1:8010/docs` for the API. Optional environment variables: `TAXI_FULLSPAN_ARTIFACTS` (default `artifacts/fullspan-2023`) and `TAXI_ZONE_LOOKUP_PATH` (default `data/reference/taxi_zones/taxi_zone_lookup.csv`). **Restart the API after pulling code changes.** A dashboard newer than the API shows `404 Not Found` for routes the old API process lacks. If `demand/live-model.json` is missing, `/fullspan/demand/live` returns `503` and the Live prediction tab cannot compute.

### Tests

`python -m unittest discover -s tests/unit` ran 84 tests, OK, in an environment built from the repo locks ([§10](FINAL_RESULTS.md#10-tests)). Outside Docker, set `TZ=UTC` and provide `/app/configs`, or 7 tests error for environment reasons (2 timezone, 5 path). The documented Docker command is in [Run the tests](#run-the-tests).

## Teammate demo and reproduction

*Earlier January/February 2024 demo, kept as history. For the final models, use [Full-span models (final)](#full-span-models-final).*

Start at [Teammate Start Here](START_HERE.md) for results and ownership. Run these commands in Windows PowerShell with Git, 64-bit Python 3.12, and Docker Desktop running Linux containers with access to the clone's drive. Network access is needed for PyPI, Docker, TLC, and replay's Maven dependencies. What was verified from a fresh clone, and what was not, is recorded in the [publication worklog](worklogs/teammate-publication.md#takeover-review-and-fresh-clone-checks).

### Clone and check out

Keep the clone path short: files in the verified bundle have relative paths up to 211 characters, and Windows limits full paths to 260 unless long paths are enabled.

```powershell
git clone https://github.com/Timothytran109/DATA226-Taxi-Fare-Prediction-Final.git C:\src\DATA-226-Final-Project
Set-Location C:\src\DATA-226-Final-Project
git switch tim/data-profiling
git rev-parse HEAD
```

**Flagged 2026-12-03:** `tim/data-profiling` was merged into `main` in PR #3, and `main` now holds all verified work. The command above records the original procedure and was not changed.

`compose.yaml` fixes the Compose project name, so the pipeline image is `data-226-final-project-pipeline` in any directory. The notebook and replay Compose files (in `docker/`, run from the repository root with `-f docker/compose.<name>.yaml`) use that image. Lock files are in `requirements/`; see the [repository map](REPO_MAP.md#moved-files-old-path--new-path) for the old names.

### Install separate runtimes

Three hash-locked environments keep the API, dashboard and MLflow dependencies apart. `python --version` must report 3.12.

```powershell
python -m venv .venv
python -m venv .venv-ui
python -m venv .venv-mlflow
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements/api.lock
.\.venv-ui\Scripts\python.exe -m pip install --require-hashes -r requirements/ui.lock
.\.venv-mlflow\Scripts\python.exe -m pip install --require-hashes -r requirements/mlflow.lock
docker compose config --quiet
docker compose build pipeline
docker compose run --rm -T pipeline taxi-smoke
```

The smoke check ends with `Pipeline smoke check passed`. The UI lock was compiled for Windows. Spark, Java and the pipeline stay inside Docker.

### Run the tests

The pipeline image has neither NumPy nor FastAPI, so the full suite installs both pinned sets into a disposable container:

```powershell
$test = @('compose','run','--rm','-T','-v','./tests:/app/tests:ro','-v','./requirements/demand-model.lock:/app/requirements.demand-model.lock:ro','-v','./requirements/api.lock:/app/requirements.api.lock:ro','pipeline','sh','-c')
docker @test "python -m pip install -q --no-cache-dir --user --require-hashes -r /app/requirements.demand-model.lock -r /app/requirements.api.lock && python -m unittest discover -s /app/tests/unit"
```

Tests that run on the host, after the installs above:

```powershell
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -p test_combined_api.py
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -p test_demand_api.py
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -p test_fare_api.py
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -p test_fare_client.py
.\.venv\Scripts\python.exe -m unittest discover -s tests/unit -p test_demand_ui.py
.\.venv-mlflow\Scripts\python.exe -m unittest discover -s tests/unit -p test_mlflow_import.py
```

### Raw-data reproduction

These commands rebuild both months from the official TLC files, in order. Use a clone **without** the bundle extracted into it. Stop on nonzero exits.

```powershell
docker compose run --rm -T pipeline taxi-ingest
docker compose run --rm -T pipeline taxi-ingest --manifest /app/configs/source-manifests/yellow-2024-02.json
docker compose run --rm -T pipeline python -m taxi_intelligence.processing.zones
docker compose run --rm -T pipeline python -m taxi_intelligence.processing.batch
docker compose run --rm -T pipeline python -m taxi_intelligence.processing.batch --month 2024-02
```

Expected counts:

| Month | Raw rows | Accepted | Quarantined | Raw SHA-256 |
|---|---:|---:|---:|---|
| January | 2,964,624 | 2,952,588 | 12,036 | `c4d59da7bbc8abaeeeb1727947ee93d9891a71acb42854bd80db1571b2030510` |
| February | 3,007,526 | 2,996,418 | 11,108 | `c76c43c18c6c6664080dd920baab4928988d5786a6b65980792ca7cd796f9f20` |

Each rebuilt validation batch gets a new ID, because its identity includes the receipt's retrieval time. January hourly targets can then be built from your own report, using the container path that `processing.batch` printed:

```powershell
docker compose run --rm -T pipeline python -m taxi_intelligence.features.zone_hourly --input-report /app/data/processed/yellow/year=2024/month=01/v1/batch=<your-id>/report.json
```

Every later stage pins exact input report checksums, so **redownloading cannot reproduce the pinned demo**. Use the verified bundle for those stages, or agree a reviewed repin after validating new artifacts. Do not disable checksum, scope or inventory checks.

### Which ignored artifacts to obtain or regenerate

| Local artifact (Git-ignored) | In bundle | Can a fresh clone regenerate it? |
|---|---|---|
| `data/raw/yellow/` Jan and Feb files and receipts | yes | Yes, with new receipts |
| `data/reference/taxi_zones/` | yes | Yes |
| `data/processed/yellow/` Jan and Feb accepted and quarantine | yes | Yes, as new batch IDs |
| `data/demand/yellow/` hourly grids and January fare-baseline report | yes | January hourly from your own report; the pinned copies and February hourly need the bundle |
| `data/demand/baseline/`, `delay-simulation/`, `model-scores/`, `gbt-scores/` | yes | Only from the pinned bundle inputs |
| `artifacts/demand-model/`, `demand-gbt/`, `fare-model/`, `fare-serving/`, `fare-time-median/` | yes | Only from the pinned bundle inputs |
| `data/replay/` replay state | no | Created by the replay run |
| `mlflow.db`, `mlruns/` | no | Created by the MLflow import, with new run IDs |
| `data/_verification/`, `data/fare-catboost/`, notebook and replay logs | no | Local evidence only; not needed |
| `.venv*` | no | Created above |

### Verified artifact bundle

The branch carries source, tests and dated evidence only. Ask Tim for `data226-verified-bundle.zip` through the team's approved file-transfer channel. The archive is **206,516,666 bytes** with SHA-256 `149cacd2701cc6fe7a8db8ee27298c67c5d98c29359fc0a22e8bf26246de420e`. Its 223 files total **230,939,851 bytes** before ZIP compression. Raw dataset sizes are in [Start Here](START_HERE.md#size-and-remaining-work).

Check the hash, extract to a short empty directory, and verify every file against the manifest:

```powershell
Get-FileHash 'C:\path\to\data226-verified-bundle.zip' -Algorithm SHA256
Expand-Archive -LiteralPath 'C:\path\to\data226-verified-bundle.zip' -DestinationPath 'C:\d226-bundle'
Set-Location C:\d226-bundle
python -c "import hashlib,json; from pathlib import Path; m=json.loads(Path('artifact-manifest.json').read_text()); bad=[p for p,v in m.items() if not Path(p).is_file() or Path(p).stat().st_size != v['size'] or hashlib.sha256(Path(p).read_bytes()).hexdigest() != v['sha256']]; assert not bad,bad; print(len(m), 'files verified')"
```

Expect `223 files verified`. Then merge `data` and `artifacts` into the clone. `robocopy` reports success with exit codes below 8. Resolve any pre-existing file that differs with its owner before copying.

```powershell
Set-Location C:\src\DATA-226-Final-Project
robocopy C:\d226-bundle\data .\data /E
robocopy C:\d226-bundle\artifacts .\artifacts /E
```

Keep the ZIP and manifest outside Git.

### Rebuild order for the pinned inputs

With the bundle in place, each stage verifies and reuses its published output:

1. Accepted batches and TLC lookup → [January hourly](#january-hourly-pickup-targets) and [February hourly](handoffs/demand-gbt.md#commands).
2. January hourly → [weekly demand baseline](handoffs/demand-baseline.md#commands) and [matched delay scenarios](#january-batch-delay-simulation) → [January demand train, then score](handoffs/demand-model.md#runtime-and-commands).
3. January accepted → [route median baseline](handoffs/fare-baseline.md), [fare linear comparison](handoffs/fare-model.md) and [fare export](handoffs/fare-serving.md).
4. Both hourly tables → [February GBT](handoffs/demand-gbt.md). Both accepted batches → [route-and-time fare select, then score](handoffs/fare-time-median.md#rerun). These offline outputs stay outside the demo API.
5. Pinned January reports → [MLflow import](handoffs/mlflow.md#reproduction-commands).

### One demo sequence

Start the [combined API](handoffs/combined-api.md#launch), then the two dashboard pages in separate PowerShell windows. All three listen on loopback.

```powershell
# API terminal
$env:PYTHONPATH = 'src'
.\.venv\Scripts\python.exe -m taxi_intelligence.serving.app
# Fare terminal
$env:PYTHONPATH = 'src'
$env:TAXI_FARE_API_BASE_URL = 'http://127.0.0.1:8000'
.\.venv-ui\Scripts\python.exe -m streamlit run src/taxi_intelligence/dashboard/fare_app.py --server.port 8501 --server.address 127.0.0.1
# Demand terminal
$env:PYTHONPATH = 'src'
$env:TAXI_DEMAND_API_BASE_URL = 'http://127.0.0.1:8000'
.\.venv-ui\Scripts\python.exe -m streamlit run src/taxi_intelligence/dashboard/demand_app.py --server.port 8502 --server.address 127.0.0.1
```

Artifact path settings, run from the repository root:

| Variable | Default |
|---|---|
| `TAXI_FARE_ARTIFACT_PATH` | `artifacts/fare-serving/january-2024/route-medians.json` |
| `TAXI_ZONE_LOOKUP_PATH` | `data/reference/taxi_zones/taxi_zone_lookup.csv` |
| `TAXI_ZONE_CONTRACT_PATH` | `configs/contracts/yellow-january-v1.json` |
| `TAXI_DEMAND_COMPARISON_PATH` | `data/demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052/comparison`, with its sibling `report.json` |
| `TAXI_FARE_API_BASE_URL` | `http://127.0.0.1:8000` |
| `TAXI_DEMAND_API_BASE_URL` | Set to `http://127.0.0.1:8000` for the combined API; the page's own default is port 8001 |

Expected results:

1. `http://127.0.0.1:8000/docs` lists `POST /fare/estimate` and `GET /demand/forecast`. The [combined smoke requests](handoffs/combined-api.md#smoke-test) return HTTP 200.
2. Fare page, route 1→1: **$105.00**. Route 1→2: **$12.80** with the overall-median notice. Requested time currently has no effect.
3. Demand page, zone 161, Jan 25 2024 19:00 on the source clock: **606** weekly forecast pickups, **533** actual pickups and the saved delay comparison; concentrated model prediction **497.4421129094179**, shown rounded.
4. [Isolated replay](worklogs/january-kafka-replay.md#commands): six events, one frozen-model forecast, 179 pickups restored at 20:00. Use the scoped reset only on your own replay. If replay is unavailable, show the saved comparison and the [recorded replay table](worklogs/january-kafka-replay.md#verification-evidence), labelled as saved evidence. The API and dashboards do not need a broker.
5. MLflow: `$env:PYTHONPATH='src'; .\.venv-mlflow\Scripts\python.exe -m taxi_intelligence.experiments.mlflow_import` reports four runs; the [UI command](handoffs/mlflow.md#reproduction-commands) shows them. These are imports of saved January reports, not logging during training.

The dashboard shows **saved** January results. The Kafka replay is a separate live run of one January example; the dashboard does not read its stream. Stop the processes you started with Ctrl+C, and `docker compose -f docker/compose.replay.yaml stop --timeout 15 kafka` for your own broker.

## January batch delay simulation

Run from the repository root with Docker and the pinned `data/demand/yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/` local publication. The job verifies its report hash, file inventory, physical schema and counts. A missing or mismatched input stops the job. Select the exact hourly batch using its report.

```powershell
docker compose build pipeline
docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p test_delay_simulation.py -v
docker compose run --rm -T pipeline python -m taxi_intelligence.features.delay_simulation
docker compose run --rm -T pipeline python -m taxi_intelligence.features.delay_simulation --verify-only
```

Stop on a nonzero exit. The CLI gives the exact report and output paths under `data/demand/delay-simulation/yellow/year=2024/month=01/v1/`. Read `scoring/` for model inputs and `scenarios/` for labels and diagnostics. The sibling `report.json` includes the frozen training rank, schemas, file inventory, and `hourly_audit` rows indexed by `hourly_audit_columns`.

The normal command reports `published` after staged and published readback or `reused` after verifying the existing identity, inventory and deterministic allocation. `--verify-only` verifies without publication writes. Preserve a stale lock or a batch without its report marker for inspection before retrying. Generated files are Git-ignored. See the [contract](CONTRACTS.md#january-batch-delay-simulation-v1) and [runtime evidence](worklogs/january-demand-delay-simulation.md#verification-evidence).

## January hourly pickup targets

From the repository root, with the pinned January validation report and its data present:

```powershell
docker compose build pipeline
docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p test_zone_hourly.py -v
docker compose run --rm -T pipeline python -m taxi_intelligence.features.zone_hourly
docker compose run --rm -T pipeline python -m taxi_intelligence.features.zone_hourly --verify-only
```

The default input is `data/processed/yellow/year=2024/month=01/v1/batch=8e64286012e892812aeae741/report.json`. The job verifies the selected batch's identity and inventory, ties it to the raw/zone receipts and v1 contract, and separately checks the accepted row count, schema and eligibility. It aggregates the sibling `accepted/` Parquet. Stop on nonzero exits.

If that report is absent, run `docker compose run --rm pipeline taxi-ingest`, then run the zone acquisition and batch validation commands in the [January validation procedure](#january-trip-validation-and-processing). If the validation job prints a different path, pass its exact container report path as `--input-report` for both hourly commands and record that actual batch and run identity. A replacement must match the pinned January raw bytes, zone reference and contract, and pass full validation readback from the current checkout. The output identity may differ with the selected input report or runtime/code identity.

The hourly CLI prints the exact report path under `data/demand/yellow/year=2024/month=01/v1/batch=<identity-prefix>/`. Read the sibling `hourly/` directory from that one report. `published` means staged and published readback passed. A normal rerun verifies the inventory and counts and returns `reused` without rewriting files. `--verify-only` returns `verified` after readback with no publication writes. If a lock or a batch without its completion report remains, preserve it and inspect the active run and partial artifacts before retrying. Generated Parquet and reports are ignored by Git. See the [January target contract](CONTRACTS.md#january-hourly-demand-targets-v1) and [Docker evidence](worklogs/january-demand-hourly.md#verification-evidence).

## January trip validation and processing

The authorized [versioned contract](VALIDATION.md) routes every original row occurrence to accepted/quarantine using pickup timestamp/month and geographic pickup-zone mapping. It does not clean unrelated nulls, deduplicate, choose targets or engineer features. Run in order from repository root (PowerShell); stop on nonzero exits:

```powershell
docker compose build pipeline
docker compose run --rm -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p "*validation.py" -v
docker compose run --rm pipeline python -m taxi_intelligence.processing.zones
docker compose run --rm pipeline python -m taxi_intelligence.processing.batch
docker compose run --rm pipeline python -m taxi_intelligence.processing.batch
docker compose -f docker/compose.notebook.yaml build
docker compose -f docker/compose.notebook.yaml run --rm notebook
```

Zone acquisition uses the official manifest and existing streamed-download/integrity helpers; ignored reference CSV/receipt live under `data/reference/taxi_zones/`. Source trips must already have a matching acquisition receipt. Processing performs no raw download/adoption. Read back every published batch and verify types, eligibility, overlapping reasons and bidirectional original-field multiset equality, including identical rows. The second batch invocation rechecks the existing identity/inventory/output data and returns `reused` without changing the original report or appending files. Notebook validation is readback only; it cannot automatically create missing outputs. Inspect the [task evidence](worklogs/january-trip-validation.md) for actual counts/results.

Outputs are under `data/processed/yellow/year=2024/month=01/v1/batch=<identity-prefix>/`, with accepted/quarantine Parquet and `report.json`. Batch identity includes input/receipt/reference/contract/code/configuration. No global overwrite or cleanup. A stale lock or incomplete final directory without a valid report requires operator review/quarantine; never delete raw files or bypass a mismatch by fabricating a report. Only a failed run's uniquely owned staging directory is automatically cleaned. Reported timezone is deterministic session configuration; raw clock values remain NTZ and New York local time/DST is still unverified.

## Ingestion results notebook

The executed [results notebook](../notebooks/01_ingestion_results.ipynb) recomputes read-only observations and chart summaries from existing data, with historical acquisition/reuse evidence labelled separately. Use the [optional notebook environment instructions](../notebooks/README.md#january-ingestion-results) to build and run it. Data/receipt mounts are read-only, and production dependencies remain unchanged. Evidence for root/notebooks execution, chart review and tests is in the [notebook worklog](worklogs/ingestion-results-notebook.md). The notebook does not perform acquisition or cleaning.

## Initial pipeline container

Implemented: a single local-Spark `pipeline` service and synthetic smoke command, not TLC ingestion or other product pipelines. Actual evidence is in [Status](STATUS.md) and the [environment worklog](worklogs/pipeline-environment.md).

Prerequisites: Docker Desktop running Linux containers, Compose v2, network access for the initial build, and bind-mount access to this repository drive. Run these PowerShell commands from the repository root; no host Python/Java/Spark installation is needed. Builds download dependencies, never TLC data.

```powershell
docker compose config
docker compose build pipeline
docker compose run --rm pipeline
docker compose run --rm pipeline
docker compose run --rm pipeline taxi-smoke --read-only
```

The two normal runs each create a fresh container, import the installed package, report Python/Java/Spark versions, start Spark, transform three synthetic rows into the asserted two-row result, overwrite only `/app/data/_smoke/pipeline.parquet`, read it back, and stop Spark. The final fresh container reads persisted output without rewriting. Failures return nonzero and log to the terminal. Never run concurrent smoke writes or broadly clean `data/`.

Runtime: Python **3.12.10**, Temurin JRE **17.0.15+6**, PySpark **3.5.6**, Py4J **0.10.9.7**. Python 3.12 matches existing Ruff tooling. Official [Spark compatibility](https://spark.apache.org/docs/3.5.6/) supports Python 3.8+ and Java 8/11/17; [PySpark installation](https://spark.apache.org/docs/3.5.6/api/python/getting_started/install.html) documents pip/local use. Release references: [Python](https://www.python.org/downloads/release/python-31210/), [Temurin](https://github.com/adoptium/temurin17-binaries/releases/tag/jdk-17.0.15%2B6). This is a fixed compatible baseline, not a newest-version claim; refresh deliberately with smoke checks before broad deployment.

No package manager was established. Use pip with hash-checked `requirements/pipeline.lock` for runtime closure and `requirements/build.lock` for pip/setuptools/wheel. Hashes were checked against PyPI metadata. The package installs non-editably without dependency re-resolution. Dockerfile pins official base image indexes by digest, verified against Registry manifests. Debian OS packages still resolve from mutable repositories; bit-for-bit image reproducibility is not claimed. To update dependencies, change pyproject and corresponding pins/hashes together, review the resolved closure, rebuild and rerun all checks.

Compose binds only `./data:/app/data` and `./artifacts:/app/artifacts`, with no repository/source mount hiding the package. Each teammate has local persistent storage, not a shared service. Runtime UID/GID defaults to 10001; CPU allocation is 2 and Spark defaults to `local[2]`. Smoke verifies writable dedicated `_smoke` directories in both mounts. Host bind permissions override image ownership. On native Linux, grant the selected non-root UID/GID access or set `PIPELINE_UID` and `PIPELINE_GID` to your host IDs for the shell. On Windows, check Docker drive sharing/access. Do not use privileged mode, Docker socket mounts or broad permission resets as workarounds.

Optional local parallelism override:

```powershell
$env:SPARK_MASTER = 'local[1]'
docker compose run --rm pipeline
Remove-Item Env:SPARK_MASTER
```

If `docker version` cannot reach the engine, start/repair Desktop manually and rerun. Do not treat host-only execution as Docker evidence. For current pipeline, service and replay procedures, use the teammate section above. CI remains pending. `.env.example` is empty because defaults suffice. Product-specific prerequisites/configuration below remain pending.

## Recording a verified procedure

When implementing a procedure, replace its pending section with prerequisites and supported versions, working directory, exact command, configuration/inputs, expected outputs, success/failure signals, write/rerun behavior, verification date/environment/scale, and a task worklog evidence link. Distinguish commands verified on a small subset from full-data execution. Do not publish plausible commands as working instructions.

## Product prerequisites and configuration - pending beyond the local demo

The initial runtime and mounts are implemented above. Kafka connectors, future services/training dependencies, data/time/split settings, tracking access and application configuration still need contracts and implementation. No credentials belong in tracked examples.

## One-month TLC ingestion

Implementation uses the [versioned January manifest](../configs/source-manifests/yellow-2024-01.json). The authoritative [ingestion contract](INGESTION.md) describes metadata validation, ignored receipts, immutable reuse and crash/lock recovery. It does not finalize cleaning, model inputs or timezone semantics. Read the [implementation evidence](worklogs/one-month-ingestion-implementation.md) for actual results/platform limitations.

From repository root, PowerShell:

Run in order and stop on any nonzero exit; do not continue against an old image after a failed build.

```powershell
docker compose config --quiet
docker compose build pipeline
docker compose run --rm -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p "test_ingestion*.py" -v
docker compose run --rm pipeline taxi-ingest
docker compose run --rm pipeline taxi-ingest
docker compose run --rm pipeline taxi-inspect --file /app/data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet --month 2024-01
```

The first acquisition must report `acquired`; the second verifies bytes/metadata/receipt and reports `reused` without a full download or rewriting original retrieval metadata. Each Compose run is a fresh container, so the rerun also tests persistence. The tests mount test code read-only, never host application code. `taxi-smoke` is unchanged and can still run independently. The image contains only the required source manifest; it is not downloaded at build time.

Receipt path: `data/raw/yellow/year=2024/month=01/yellow_tripdata_2024-01.parquet.receipt.json`. Raw files, receipts, locks and partials under data stay ignored. Only manifest metadata belongs in Git. For an isolated diagnostic acquisition use `taxi-ingest --data-root /app/data/_verification/fresh-download`; the manifest remains unchanged and its path below data is retained. Record that generated location; never use it to silently replace canonical outputs.

The existing `data/raw/year=2024/month=01/` file is preserved, not adopted or moved. Compare hashes only after fresh acquisition; equality does not retrospectively establish the old copy's provenance. Inspection reads all rows/columns and reports quality observations separately; it never cleans or rewrites raw records. A final file without a valid receipt or an existing lock requires explicit operator review per the recovery contract, not an overwrite flag. No automatic stale-lock removal is provided.

The earlier [2026-11-30 NOT IMPLEMENTED verdict](worklogs/one-month-ingestion-verification.md) remains historical evidence; see the dated implementation log for new results rather than treating earlier smoke checks as ingestion proof.

## Broader processing and features — pending beyond the verified pilots

Document Spark cleaning and normalization, input/output reconciliation, join checks, accepted feature contracts, and repeatable writes. Validate time handling, incomplete source coverage versus zero pickups, and lag information availability before temporal feature construction.

## Further training and evaluation — pending beyond the verified pilots

Document chronological split configuration, fitted preprocessing boundaries, baseline/model execution, metrics and units, MLflow run references, and artifact retrieval. Cover both tasks. Verify a small model/preprocessing reload before handoff; do not invent run IDs or results.

## Scheduled/manual retraining and model management — future work (dropped by D-014)

Dropped from the final scope by [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models). The procedure below is kept for future work only.

Accepted design is authoritative in the [lifecycle contract](CONTRACTS.md#retraining-and-model-lifecycle) and recorded in [D-006](DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining). No worker, scheduler, management UI, training command, activation command or authorization mechanism is implemented or selected here.

Once implemented, verify and document these operator procedures with actual evidence:

1. Select demand or fare on **Model Management**, inspect planned dates and validated snapshot/manifest, and confirm full coverage under the [window policy](CONTRACTS.md#coverage-and-chronological-separation). Report insufficient coverage/lineage conflicts; never silently shorten the window or consume reserved final test/replay data.
2. Submit **Train candidate** as an authorized operator and receive a job ID promptly. Verify scheduled requests use the same background pipeline, real-calendar cadence, and same-model concurrency guard. Observe queued/running/evaluating/completed/failed status while the current version keeps serving.
3. Inspect MLflow/job records, actual artifacts, incumbent/candidate comparison on the same later unseen month, and check results. Validate earlier tuning boundaries. A failed run needs failure evidence, not a fabricated artifact; completed status does not imply eligibility.
4. Use **Activate candidate** only when agreed checks passed, including the still-TBD numerical/zone criteria. Verify the selected task version/preprocessing is loaded by all relevant serving/scoring consumers; metadata/alias changes alone are insufficient. Verify prediction version attribution and independent demand/fare activation.
5. Keep prior versions retrievable and verify rollback loading. Document partial reload/recovery and in-flight prediction handling once those designs are agreed. Never claim successful activation/rollback from a pointer update alone.

Exact mechanisms, command/API payloads, schedule anchor/timezone, retention, statuses on execution failure/restart, and evidence locations remain TBD. Retraining can be demonstrated separately from historical replay. Label any proposed reduced-data mode or historical schedule simulation clearly; do not silently replace full evaluation or use replay time as the real calendar.

## Broader service and live UI integration

Document fixed demand model/runtime loading, prediction storage/retrieval, accepted API requests/responses/errors, separate interactive fare prediction, Streamlit refresh/replay visualization, and shutdown/recovery after implementation. The demand flow is committed to streaming-driven fixed-model inference; scoring placement/trigger mechanics, retrieval, and refresh remain unresolved. Use **Historical replay — live processing**. The verified loopback demo is documented above. Broader service topology remains open.

## January Midtown Center Kafka replay

Use the [replay worklog](worklogs/january-kafka-replay.md#commands) for the tested start, run, and reset procedure for the isolated one-case Compose project. It uses the pinned January scenario and frozen model. The job advances the simulated clock from 19:00 to 20:00, verifies restoration, and leaves one forecast and its evaluation report under the ignored replay directory. The procedures below cover the broader replay design.

## Kafka historical replay and streaming — future work for the final models

Under [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models), replay was not run on the final models. The January prototype above is the verified extent. The list below applies if the work is resumed.

Build batch ingestion/cleaning and evaluated models first, then integrate streaming. This is implementation order, not reduced scope; see [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming). Tim owns replay/Kafka/Docker and streaming ingestion/aggregation; Kaushik owns demand features/scoring consistency; they jointly define the [aggregation-to-scoring contract](CONTRACTS.md#historical-replay-and-streaming-contracts).

Before publishing executable procedures, agree and document:

1. Held-out chronological replay coverage and permitted historical lag initialization; no future data or post-trip fields exposed at pickup time for pickup forecasts.
2. Kafka schema/topic/key/identity, simulated replay clock/speed/order, timestamp/timezone/daylight-saving semantics, and field availability.
3. Spark event-time/watermark/late-event policy, window completion, forecast issue times, aggregation/feature interface, checkpoints and recovery.
4. Fixed active-model scoring and preprocessing/runtime handoff; replay does not retrain or implicitly activate models. Separate retraining follows the lifecycle contract. Updated inputs trigger scoring without a guarantee of changed numerical predictions.
5. Prediction output identity/storage/retrieval, dashboard refresh/progress/count views, and matching forecast/actual target-hour comparisons.
6. Duplicate disposition, replay/run separation, reset of relevant offsets/state/checkpoints/outputs, and reproducible restart/reset checks. Do not publish destructive cleanup instructions before paths and lifecycle are agreed.

These broader choices remain pending. See the bounded January replay commands above. No exactly-once guarantee is established. Record actual bounded replay, restart/recovery, and reset evidence before claiming reproducibility.

## Validation — pending application procedures

Add commands for small fixtures, contract tests, rerun checks, model reload/inference checks, and lightweight CI only after implementation. State the environment and scope of evidence. The [bootstrap worklog](worklogs/documentation-bootstrap.md) records the initial documentation-only checks; these do not validate the application.

The [scope-update worklog](worklogs/streaming-scope-update.md) records replay documentation checks; the [retraining worklog](worklogs/retraining-design.md) records this update's checks. Review the [proposed demo acceptance criteria](PROJECT.md#proposed-demo-acceptance-criteria--pending-team-review) before converting them to checks. Include event availability/leakage, lag context, late events, duplicate/reset/recovery, target-hour alignment, and UI freshness tests as appropriate to accepted contracts. For retraining implementation, verify window eligibility/no shortening, clean shared evaluation, protected final data, failed-job records, concurrent-request prevention, authorized gates, serving continuity, actual version reload/rollback and prediction attribution.

## Troubleshooting — investigation guide, not observed failures

| Symptom when implementation exists | Evidence to inspect | Coordination |
|---|---|---|
| Missing files or unexpected schema | Manifest, source coverage, observed schema, normalization rules | Tim and affected data consumers |
| Row-count inflation or loss | Join cardinality, unmatched keys, retained/rejected counts | Producer/component owner |
| Incorrect hour/lag behavior | Timezone, daylight-saving handling, issue time, source completeness | Tim and Kaushik |
| Model reload or prediction mismatch | Runtime, fitted preprocessing, feature order/types, model/data identity | Model owner and Kaushik |
| UI request/result mismatch | Accepted API schema, availability, evaluation retrieval | Kaushik and Tramy |
| Replay/observed-count discrepancy | Event identity/order/coverage, clock, late-event policy, offsets/state/checkpoints, reset/run boundaries | Tim; Kaushik for feature/scoring effects |
| Forecast timing or stale display | Simulated issue/target hours, lag availability, scoring outputs/retrieval, refresh state | Kaushik and Tramy, with Tim for aggregation |
| Ineligible training or comparison | Full validated window, snapshot, current/candidate lineage, reserved final period, chronological tuning boundaries | Task model owner and data owner |
| Activation claims but old version serves | Actual consumer-loaded version/preprocessing, prediction attribution and reload confirmation; alias metadata alone is insufficient | Serving/scoring and task model owners |

Record actual failures and attempted repairs in the task worklog. Follow the bounded repair limit in [AGENTS.md](../AGENTS.md) and assign compatibility fixes to their originating component owners.
