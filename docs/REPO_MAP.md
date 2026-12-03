# Repository map

Where everything lives, what is final and what is earlier pilot work, and where files moved. Start here if you are an assistant or a new teammate trying to find a file. Scope and results are authoritative elsewhere: [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models) for scope, [Final results](FINAL_RESULTS.md) for numbers, [Runbook](RUNBOOK.md) for commands.

## What stays on the front page (repository root)

| File | Why it is at the root |
|---|---|
| `README.md` | GitHub renders it as the project front page |
| `AGENTS.md`, `CLAUDE.md` | Assistants look for these at the root; `CLAUDE.md` only points to `AGENTS.md` |
| `compose.yaml` | The main Docker Compose file; `docker compose` finds it with no `-f` flag, and it fixes the project name `data-226-final-project` |
| `pyproject.toml` | Python package metadata; tools expect it at the root |
| `.gitignore`, `.gitattributes`, `.dockerignore`, `.env.example` | Tools read these only from the root. `.env.example` is empty |
| `.github/` | GitHub only reads workflows from here (`workflows/tests.yml`) |

Everything else is in a folder.

## Folder layout

| Path | What it holds |
|---|---|
| `src/taxi_intelligence/` | All Python code (see below) |
| `tests/unit/` | Unit tests (`python -m unittest discover -s tests/unit`); `tests/fixtures/` and `tests/integration/` are empty placeholders |
| `configs/source-manifests/` | One JSON manifest per downloaded source file: Yellow Taxi 2023-01 to 2024-02 and the zone lookup |
| `configs/contracts/` | Validation contracts for January and February 2024 |
| `requirements/` | Dependency lock files (hash-checked) and their `.in` sources; see the table below |
| `docker/` | Dockerfiles, the optional-notebook and Kafka-replay Compose files, and the replay package resolver `replay-ivy.xml` |
| `docs/` | Project documentation: scope, architecture, contracts, status, runbook, results |
| `docs/worklogs/` | One evidence record per task; historical, see [Moved files](#moved-files-old-path--new-path) |
| `docs/handoffs/` | Dated component handoffs, indexed from [Start here](START_HERE.md) |
| `docs/references/` | Assignment guidelines, proposal and TLC data dictionary (PDFs) |
| `notebooks/` | The executed ingestion-results notebook and its README |
| `pipelines/` | `execute_notebook.py`, the notebook runner used by the notebook Compose file |
| `reports/` | Empty placeholders (`figures/`, `final/`, `presentation/`) |
| `data/`, `artifacts/` | Local data and generated models; only their `README.md` is tracked, everything else is Git-ignored |

## Requirements files

Each environment has its own lock file so that the heavy pipeline image stays small.

| File | Used for | Installed by |
|---|---|---|
| `requirements/build.lock` | pip, setuptools and wheel, installed first | `docker/Dockerfile.pipeline`, CI |
| `requirements/pipeline.lock` | PySpark and PyArrow for the pipeline image | `docker/Dockerfile.pipeline`, CI |
| `requirements/demand-model.lock` | Spark MLlib model runs (adds NumPy) | CI, the replay container, the RUNBOOK test commands |
| `requirements/api.in`, `api.lock` | FastAPI serving | Local API venv, CI |
| `requirements/ui.in`, `ui.lock` | Streamlit dashboard | Local dashboard venv |
| `requirements/mlflow.in`, `mlflow.lock` | MLflow tracking (isolated; Windows/macOS/Linux) | Local MLflow venv |
| `requirements/notebook.in`, `notebook.lock` | Optional notebook tools | `docker/Dockerfile.notebook` |

Install with `--require-hashes`, for example `python -m pip install --require-hashes -r requirements/api.lock`.

## Docker and Compose

| File | Run from the repository root with |
|---|---|
| `compose.yaml` | `docker compose run --rm pipeline ...` (service `pipeline`; builds `docker/Dockerfile.pipeline`) |
| `docker/compose.notebook.yaml` | `docker compose -f docker/compose.notebook.yaml run --rm notebook` (builds `docker/Dockerfile.notebook` on top of the pipeline image) |
| `docker/compose.replay.yaml` | `docker compose -f docker/compose.replay.yaml ...` (the Kafka replay prototype; separate project `data226-january-replay`) |

The two files in `docker/` use `../` for host paths because Compose resolves relative paths against the folder of the Compose file. Paths inside containers (`/app/...`, `/workspace/...`) are unchanged.

## Code: final models and earlier pilot

The final project is the **full-span** work: train 2023, validate January 2024, test February 2024. Everything labelled January or February below is the earlier pilot that came first; it is kept because tests, the cleaning step and the Kafka prototype still use it.

| Area | Final (full-span) | Earlier pilot or supporting |
|---|---|---|
| Training | `models/fullspan_train.py` | `models/demand/{baseline,model,gbt}.py`, `models/fare_{baseline,model,time_median}.py` (January/February pilot) |
| API | `serving/fullspan_app.py` (port 8010) | `serving/app.py`, `demand_app.py`, `fare_app.py`, `routes/`, `live_demand.py`, `demand_results.py` |
| Dashboard | `dashboard/fullspan_app.py` (port 8503) | `dashboard/demand_app.py`, `fare_app.py`, `fare_client.py` |
| MLflow | `experiments/fullspan_mlflow.py` | `experiments/mlflow_import.py`, `mlflow_logging.py` |
| Cleaning and ingestion | `ingestion/` (acquire, inspect, profile, CLI), `processing/` (`batch.py`, `validation.py`, `zones.py`) | `features/` (hourly demand grids, delay simulation) |
| Streaming | none; future work | `replay/january_midtown.py` (one Midtown Center forecast through Kafka) |
| Shared | `common/timestamps.py` (timezone-safe Spark timestamps), `smoke.py` | `models/export_live_demand.py`, `fare_serving.py`, `fare_demo_artifact.py` |

Command-line entry points installed by the package: `taxi-smoke`, `taxi-ingest`, `taxi-inspect`. The run commands for the final models are in [Runbook: full-span models](RUNBOOK.md#full-span-models-final).

## Documentation map

| Question | Document |
|---|---|
| What is the final scope? | [Decisions D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models), [Project](PROJECT.md) |
| What are the results? | [Final results](FINAL_RESULTS.md) |
| How do I run it? | [Runbook](RUNBOOK.md), [Demo run sheet](DEMO_RUNSHEET.md) |
| What is built and verified? | [Status](STATUS.md), [Start here](START_HERE.md) |
| How is it designed? | [Architecture](ARCHITECTURE.md), [Contracts](CONTRACTS.md) |
| How is data checked? | [Ingestion](INGESTION.md), [Validation](VALIDATION.md) |
| How should an assistant work here? | [AGENTS.md](../AGENTS.md), [AI playbook](AI_PLAYBOOK.md) |
| What happened on a past task? | [Worklogs](worklogs/README.md), [handoffs](handoffs/) |

## Git-ignored locally

`data/*` and `artifacts/*` (except their READMEs), `.venv*/`, `venv/`, `mlruns/`, `mlartifacts/`, `mlflow.db`, `*.log`, `.env` files other than `.env.example`.

## Moved files (old path → new path)

Moved on 2026-12-03. Worklogs and handoffs written before then still use the old names; read them with this table. File contents, hashes and container paths did not change.

| Old path | New path |
|---|---|
| `requirements.lock` | `requirements/pipeline.lock` |
| `build-requirements.lock` | `requirements/build.lock` |
| `requirements.demand-model.lock` | `requirements/demand-model.lock` |
| `requirements.api.in`, `requirements.api.lock` | `requirements/api.in`, `requirements/api.lock` |
| `requirements.ui.in`, `requirements.ui.lock` | `requirements/ui.in`, `requirements/ui.lock` |
| `requirements.mlflow.in`, `requirements.mlflow.lock` | `requirements/mlflow.in`, `requirements/mlflow.lock` |
| `requirements.notebook.in`, `requirements.notebook.lock` | `requirements/notebook.in`, `requirements/notebook.lock` |
| `compose.notebook.yaml` | `docker/compose.notebook.yaml` |
| `compose.replay.yaml` | `docker/compose.replay.yaml` |

Unchanged: `compose.yaml`, `pyproject.toml`, `src/`, `tests/`, `configs/`, `docker/Dockerfile.*`, `docker/replay-ivy.xml`. Container-side names such as `/app/requirements.demand-model.lock` and `/tmp/requirements.notebook.lock` are also unchanged.
