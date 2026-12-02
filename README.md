# NYC Taxi Intelligence

DATA 226 final project — Group 6

An end-to-end data engineering and machine learning system using
NYC TLC Yellow Taxi trip records to forecast hourly pickups by
taxi zone and estimate trip fares.

Team: Timothy Tran, Kaushik Hariharan, Tramy Nguyen

## Teammate Start Here

**[Start here](docs/START_HERE.md)** for the research question, verified results, owners, artifact lineage, and outstanding work. The [Runbook](docs/RUNBOOK.md#teammate-demo-and-reproduction) has the fresh-checkout setup, verified bundle instructions, one local demo sequence and a saved-results fallback.

January and February acquisition, validation and zone-hour demand grids have verified outputs. The current demo pairs a combined FastAPI server with two Streamlit pages. It serves saved January weekly demand forecasts and January plain route-median fares. The separate Kafka/Spark replay is a live local run of one January example. February's boosted-tree demand correction and completed route-and-time fare comparison are offline evaluations. MLflow contains four imported January evaluation runs.

The [January notebook](notebooks/01_ingestion_results.ipynb) records raw and accepted data quality and coverage.

| Headline result (held-out, lower is better) | Baseline | Alternative |
|---|---:|---:|
| January demand, pickups per zone-hour, Jan 25–31 | weekly **2.980** (served) | linear model 3.485 |
| February demand, Feb 22–29 | weekly 3.893 | GBT 3.434 (offline) |
| January fare, USD per trip, Jan 25–31 | route median **2.989** (served) | linear model 6.085 |
| February fare, USD per trip, Feb 22–29 | route median 3.057 | route-and-time median 2.908 (offline) |

Under matched simulated delays, the January linear model's MAE rose by 0.052 when the same withheld volume was spread across zones and by 0.350 when concentrated in ten zones. All delays are simulated; TLC data has no arrival timestamps. Figures from different weeks are not comparable.

## Goals

- Process a meaningfully large public dataset using Apache Spark.
- Forecast next-hour pickup counts by taxi zone.
- Estimate trip fares using explicitly defined inputs.
- Compare models against simple baselines on chronological splits.
- Replay held-out historical events through Kafka and Spark Structured Streaming.
- Update demand features and score a fixed trained model as events become available.
- Expose predictions through FastAPI.
- Present results through Streamlit.
- Support reproducible processing, training, and execution.

Recorded pickups represent observed trip activity, not total unmet
demand or available taxi supply.

## System

Verified locally:

1. Download official TLC Parquet files and record receipts.
2. Validate and route trips with Spark into accepted and quarantine datasets.
3. Build zone-hour pickup grids, delay scenarios, baselines and Spark MLlib models.
4. Serve saved January demand results and January route-median fares through one FastAPI app, shown in two Streamlit pages.
5. Replay one January forecast through Kafka and Spark Structured Streaming, separately from the dashboard.
6. Import the January evaluation reports into a local MLflow experiment.

The target design, including broader replay, live dashboard retrieval and CI, is in
[Architecture](docs/ARCHITECTURE.md). Kafka historical replay and Spark Structured Streaming are committed
deliverables under [D-005](docs/DECISIONS.md#d-005--committed-historical-replay-and-streaming); the source is historical replay and the
dashboard label for a future live view is **Historical replay — live processing**.

## Accepted retraining design

Demand and fare versions/activation are independent. Every three months,
or through **Train candidate**, the same background pipeline trains a candidate
from scratch using 12 complete validated months and evaluates on a later
complete month. The current model continues serving. A **Model Management**
page will show dates, job status and comparisons; authorized operators may
use **Activate candidate** only after agreed checks pass. Activation must
reload running consumers, retain prediction version attribution and support rollback.

These are accepted plans under [D-006](docs/DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining),
not working capabilities. Coverage, tuning/test separation, job records,
controls and unresolved mechanisms are authoritative in the
[retraining contract](docs/CONTRACTS.md#retraining-and-model-lifecycle).

## Technology stack

- Python 3.12, PySpark 3.5.6 and Spark MLlib in a Docker pipeline image
- Kafka (Confluent 7.8.0) and Spark Structured Streaming for the isolated replay
- FastAPI and Uvicorn, Streamlit, MLflow 3.18.0
- Docker Compose; GitHub Actions is planned but not implemented

Dependencies are pinned in `pyproject.toml` and hash-checked lock files: the
pipeline (`requirements.lock`), API (`requirements.api.lock`), dashboard
(`requirements.ui.lock`), MLflow (`requirements.mlflow.lock`), MLlib runs
(`requirements.demand-model.lock`) and notebook (`requirements.notebook.lock`).

## Team ownership

| Area | Primary owner |
|---|---|
| Data foundation, Kafka replay, streaming aggregation, and integration | Timothy |
| Demand features/modeling, streaming scoring, MLflow, and API serving | Kaushik |
| Fare modeling, dashboard refresh/replay visualization, and user setup docs | Tramy |

The authoritative [ownership details](docs/PROJECT.md#ownership) define
component responsibilities and shared expectations.

## Repository guide

| Path | Purpose |
|---|---|
| src/taxi_intelligence/ | Ingestion, processing, features, models, replay, serving, dashboard and MLflow import |
| pipelines/ | Notebook execution helper |
| configs/ | Versioned source manifests and validation contracts |
| tests/unit/ | Focused unit and fixture tests |
| docker/ | Pipeline and notebook Dockerfiles and replay resolver; Compose files sit at the root |
| docs/ | Shared project context and technical documentation |
| [docs/handoffs/](docs/START_HERE.md) | Dated component handoffs, indexed from Start Here |
| [docs/worklogs/](docs/worklogs/README.md) | Task evidence |
| [notebooks/](notebooks/README.md) | Executed ingestion results, tables/charts and exploration conventions |
| [data/](data/README.md) | Local data guidance; contents are Git-ignored |
| [artifacts/](artifacts/README.md) | Generated model and result guidance; contents are Git-ignored |
| reports/ | Placeholders for report, figures, and presentation |

## Getting started

Follow the [Runbook](docs/RUNBOOK.md#teammate-demo-and-reproduction) from a checked-out team branch. It includes the separate API, UI and MLflow environments and exact January and February data commands. Obtain the checksum-verified bundle for the current pinned demo.

## Shared project context

Read these before starting work:

1. [Agent Instructions](AGENTS.md)
2. [Project Scope](docs/PROJECT.md)
3. [AI Engineering Playbook](docs/AI_PLAYBOOK.md)
4. [Architecture](docs/ARCHITECTURE.md)
5. [Shared Contracts](docs/CONTRACTS.md)
6. [Current Status](docs/STATUS.md)
7. Relevant [Decisions](docs/DECISIONS.md)

## Development workflow

- Work from a GitHub issue with acceptance criteria.
- Use a task branch.
- Read the shared project context before implementation.
- Read or create the [task worklog](docs/worklogs/README.md) before implementation.
- Propose shared contract changes before implementing them.
- Run relevant checks and record actual results and milestone updates in the worklog.
- Open a pull request and obtain teammate review.
- Update affected documentation in the same pull request.

## AI-assisted development

Team members may use different coding assistants.

Shared repository documents provide project context.
Private conversations do not establish accepted team decisions.

AI-assisted changes follow the same testing, documentation,
and review requirements as other changes.

Start at [AGENTS.md](AGENTS.md) and follow the
[playbook](docs/AI_PLAYBOOK.md). Instruction files guide behavior;
they do not enforce checks or guarantee automatic reading by every tool.

## Data source

[NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)

January and February 2024 Yellow Taxi files are acquired and verified: together
100,310,925 bytes of Parquet and 158,338,390 bytes of uncompressed column chunks,
well below the guideline's rough 10 GB. Broader coverage has not been acquired or
measured; see [size and remaining work](docs/START_HERE.md#size-and-remaining-work). See the
[verified assignment summary](docs/PROJECT.md#assignment-requirements-and-deliverables)
and [original proposal versus current scope](docs/PROJECT.md#source-authority-and-proposal-differences).
The original proposal is historical evidence; later accepted streaming and
retraining decisions remain current scope authority.
