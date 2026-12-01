# NYC Taxi Intelligence

DATA 226 final project — Group 6

An end-to-end data engineering and machine learning system using
NYC TLC Yellow Taxi trip records to forecast hourly pickups by
taxi zone and estimate trip fares.

Team: Timothy Tran, Kaushik Hariharan, Tramy Nguyen

## Project status

Initial pipeline container and synthetic smoke entry point are implemented.
Runtime checks and their scope are recorded in [Status](docs/STATUS.md) and the
[environment worklog](docs/worklogs/pipeline-environment.md). Manifest-driven January 2024 ingestion is now implemented; see the
[ingestion runbook](docs/RUNBOOK.md#one-month-tlc-ingestion) and dated evidence
before inferring acquisition success. Cleaning, model training, Kafka, CI and
application services remain unimplemented.

Features described below are planned unless marked implemented.
See [Project Status](docs/STATUS.md) for verified capabilities,
current blockers, and upcoming milestones.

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

## Planned architecture

1. Download source files and record their provenance.
2. Validate and clean trips with Spark.
3. Build demand and fare feature datasets.
4. Train and evaluate Spark MLlib models.
5. Record experiments and artifacts with MLflow.
6. Replay held-out chronological historical trip events through Kafka.
7. Aggregate replayed events with Spark Structured Streaming, update demand
   features, and run inference with a fixed trained demand model.
8. Expose demand outputs and separate interactive fare prediction through FastAPI.
9. Display replay progress, forecasts, and evaluation results in Streamlit.

The initial Docker pipeline environment is implemented; see [Runbook](docs/RUNBOOK.md#initial-pipeline-container).
GitHub Actions is planned to run lightweight checks on pull requests.

Kafka historical replay and Spark Structured Streaming are committed
deliverables under [D-005](docs/DECISIONS.md#d-005--committed-historical-replay-and-streaming).
Build the batch foundation first, then integrate streaming; this is implementation
order. The source is historical replay. The dashboard label is
**Historical replay — live processing**. Online model retraining is outside
the replay path; new events invoke the fixed active demand model.
None of these runtime capabilities is implemented yet.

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

- Python and PySpark
- Spark MLlib
- Kafka and Spark Structured Streaming
- MLflow
- FastAPI
- Streamlit
- Docker Compose (initial pipeline container; future topology remains TBD)
- GitHub Actions

Initial pipeline runtime and build dependencies are pinned in pyproject.toml and
hash-checked lock files; [Runbook](docs/RUNBOOK.md#initial-pipeline-container)
records compatibility references. Future service dependencies remain unresolved.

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
| src/taxi_intelligence/ | Installed package with synthetic smoke entry point; other packages remain placeholders |
| pipelines/ | Placeholder for pipeline entry points |
| configs/ | Placeholder for dataset and execution configuration |
| tests/ | Placeholder fixture, unit, and integration directories |
| docker/ | Pipeline Dockerfile; root compose.yaml defines the pipeline service |
| docs/ | Shared project context and technical documentation |
| [docs/worklogs/](docs/worklogs/README.md) | Task evidence and handoffs |
| [notebooks/](notebooks/README.md) | Exploration conventions; no notebooks yet |
| [data/](data/README.md) | Local data guidance; no source files yet |
| [artifacts/](artifacts/README.md) | Generated artifact guidance; no models yet |
| reports/ | Placeholders for report, figures, and presentation |

## Getting started

The initial synthetic pipeline check has executable setup instructions. Product pipelines remain pending.

Verified commands will be maintained in
[RUNBOOK.md](docs/RUNBOOK.md).
Do not assume planned commands already work.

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

Selected source files, coverage, and checksums will be recorded
in a dataset manifest whose format/location remain TBD in
[Contracts](docs/CONTRACTS.md). Final period and measured data size are
unresolved; develop on a small subset first. See the
[verified assignment summary](docs/PROJECT.md#assignment-requirements-and-deliverables)
and [original proposal versus current scope](docs/PROJECT.md#source-authority-and-proposal-differences).
The original proposal is historical evidence; later accepted streaming and
retraining decisions remain current scope authority.
