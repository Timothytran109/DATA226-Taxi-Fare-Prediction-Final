# NYC Taxi Intelligence

DATA 226 final project — Group 6

An end-to-end data engineering and machine learning system using
NYC TLC Yellow Taxi trip records to forecast hourly pickups by
taxi zone and estimate trip fares.

Team: Timothy Tran, Kaushik Hariharan, Tramy Nguyen

## Teammate Start Here

**[Start here](docs/START_HERE.md)** for the research question, verified results, owners, artifact lineage, and outstanding work. The [Runbook](docs/RUNBOOK.md#teammate-demo-and-reproduction) has the fresh-checkout setup, verified bundle instructions, one local demo sequence and a saved-results fallback.

**Final results: [docs/FINAL_RESULTS.md](docs/FINAL_RESULTS.md).** The final models are trained with Spark on **14 months of NYC TLC Yellow Taxi data (2023-01 to 2024-02)**: 44,282,376 raw trips and 43,871,310 accepted. That is 6.37 GB decoded in memory, 1.19 GB as uncompressed Parquet column chunks and 0.74 GB on disk. Training uses all of 2023, validation January 2024 and test February 2024 (data the models never saw). Scope: [D-014](docs/DECISIONS.md#d-014--final-scope-full-span-batch-models).

| Final result (test = February 2024, MAE, lower is better) | Baseline | Model |
|---|---:|---:|
| Demand, pickups per zone-hour (183,048 zone-hours) | weekly 3.680; previous-hour 4.494 | **linear regression 3.499 (served)**; GBT 3.768 |
| Fare, USD per trip (2,937,684 trips) | — | **2023 route median 2.952 (served)**; linear regression 6.333 |

**Final report:** [reports/final/NYC_Taxi_Intelligence_Final_Report.docx](reports/final/NYC_Taxi_Intelligence_Final_Report.docx) (IEEE double-column format). It is generated from [`build_report.py`](reports/final/build_report.py) and [`make_figures.py`](reports/final/make_figures.py), and every number in it comes from [Final results](docs/FINAL_RESULTS.md).

Validation (January 2024) picks the same winners. The demo is the full-span FastAPI app and Streamlit dashboard: Demand forecast, Live prediction, Fare estimate, Model scorecard. See the [run-sheet](docs/DEMO_RUNSHEET.md).

*Earlier history (January/February 2024 windows, not the final results).* January and February acquisition, validation and zone-hour demand grids have verified outputs. The earlier demo paired a combined FastAPI server with two Streamlit pages serving saved January weekly demand forecasts and January plain route-median fares. The separate Kafka/Spark replay is a live local run of one January example. February's boosted-tree demand correction and completed route-and-time fare comparison are offline evaluations. MLflow also contains four imported January evaluation runs. The [January notebook](notebooks/01_ingestion_results.ipynb) records raw and accepted data quality and coverage.

| Earlier headline result (held-out, lower is better) | Baseline | Alternative |
|---|---:|---:|
| January demand, pickups per zone-hour, Jan 25–31 | weekly **2.980** (served) | linear model 3.485 |
| February demand, Feb 22–29 | weekly 3.893 | GBT 3.434 (offline) |
| January fare, USD per trip, Jan 25–31 | route median **2.989** (served) | linear model 6.085 |
| February fare, USD per trip, Feb 22–29 | route median 3.057 | route-and-time median 2.908 (offline) |

Under matched simulated delays, the January linear model's MAE rose by 0.052 when the same withheld volume was spread across zones and by 0.350 when concentrated in ten zones. All delays are simulated; TLC data has no arrival timestamps. Figures from different weeks are not comparable.

## Goals

- Process a meaningfully large public dataset using Apache Spark: 14 months, 44.3 million trips (done).
- Forecast next-hour pickup counts by taxi zone (done).
- Estimate trip fares using explicitly defined inputs (done).
- Compare models against simple baselines on chronological splits: train 2023, validate January 2024, test February 2024 (done).
- Expose predictions through FastAPI and present them through Streamlit, including live recomputation of the demand forecast (done).
- Support reproducible processing, training and execution: MLflow, Docker and hash-pinned locks (done; a clean Docker rerun of the 14-month training reproduced every count and metric, see [reproduce](docs/FINAL_RESULTS.md#12-reproduce)).
- Replay held-out events through Kafka and Spark Structured Streaming and score a fixed model as events arrive: a January 2024 prototype works; replay for the final models is future work.

Recorded pickups represent observed trip activity, not total unmet
demand or available taxi supply.

## System

Final pipeline, verified ([details](docs/FINAL_RESULTS.md)):

1. Read the 14 official TLC monthly Parquet files (2023-01 to 2024-02).
2. Clean them with Spark into accepted and quarantined trips, with a reason for every quarantined row.
3. Build the zone-hour pickup grid and features, then train and evaluate demand (baselines, linear regression, GBT) and fare (route median, linear regression) models with Spark MLlib on 2023. Validate on January 2024 and test on February 2024.
4. Serve the chosen models through FastAPI (`serving/fullspan_app.py`) and a Streamlit dashboard (`dashboard/fullspan_app.py`).
5. Log both training runs to MLflow.

Earlier and prototype work: TLC download receipts and January/February validation, the January delay pilot, a Kafka + Spark Structured Streaming replay of one January forecast, and the January combined API. Replay for the final models and live dashboard retrieval are future work under [D-014](docs/DECISIONS.md#d-014--final-scope-full-span-batch-models). [Architecture](docs/ARCHITECTURE.md) shows both.

## How it works

Seven diagrams, from the big picture to the details. They use [Mermaid](https://mermaid.js.org/), which GitHub renders directly; to edit one, paste its code into [mermaid.live](https://mermaid.live). Figures are from [Final results](docs/FINAL_RESULTS.md).

### 1. The whole project

Raw taxi trips go in one end; a dashboard that predicts demand and fares comes out the other.

```mermaid
flowchart TD
    TLC["NYC TLC Yellow Taxi trips<br/>14 monthly Parquet files, Jan 2023 to Feb 2024"] --> CLEAN["Spark cleaning<br/>every trip kept, invalid ones quarantined with a reason"]
    CLEAN --> FEAT["Features<br/>zone-hour pickup grid with lags, trip-level fare data"]
    FEAT --> DEMAND["Demand models<br/>next-hour pickups per zone, trained on 2023"]
    FEAT --> FARE["Fare models<br/>trip fare estimate, trained on 2023"]
    DEMAND --> EVAL["Evaluate on later months<br/>validate Jan 2024, test Feb 2024"]
    FARE --> EVAL
    EVAL --> ART["Saved models and report.json"]
    ART --> MLF["MLflow<br/>2 logged runs"]
    ART --> API["FastAPI service"]
    API --> UI["Streamlit dashboard<br/>4 tabs"]

    classDef data fill:#e8f1f2,stroke:#0f6b7a,color:#10343b
    classDef model fill:#fdf1dc,stroke:#c78a1f,color:#4a3205
    classDef serve fill:#0f6b7a,stroke:#0b4f5a,color:#ffffff
    class TLC,CLEAN,FEAT data
    class DEMAND,FARE,EVAL,ART,MLF model
    class API,UI serve
```

### 2. Train, validate, test: always forward in time

Models learn from 2023 only, then are judged on later months they never saw, so the results are not flattered by looking ahead.

```mermaid
gantt
    title Chronological split with no overlap
    dateFormat YYYY-MM-DD
    axisFormat %b %Y
    section Data
    Train on all of 2023 :done, train, 2023-01-01, 2024-01-01
    Validate on Jan 2024 :active, val, 2024-01-01, 2024-02-01
    Test on Feb 2024, never seen :crit, test, 2024-02-01, 2024-03-01
```

### 3. What cleaning does to the data

Spark keeps every trip. A trip that fails an eligibility rule is set aside with its reason instead of being deleted. Only two of the four rules occurred in this data: a pickup zone that isn't a real geographic zone (such as "Unknown" or "Outside of NYC") and a pickup date outside its own month. The other two rules, a missing pickup time and a missing pickup zone, never fired.

```mermaid
flowchart TD
    RAW["44,282,376 raw trips"] --> RULES{"Pickup eligibility rules<br/>applied in Spark"}
    RULES -->|"pass"| ACC["43,871,310 accepted<br/>(99.07%)"]
    RULES -->|"fail, reason recorded"| Q["411,066 quarantined<br/>(0.93%)"]
    Q --> R1["410,303 pickup zone<br/>not geographic"]
    Q --> R2["763 pickup<br/>outside its month"]

    classDef ok fill:#e6f4ea,stroke:#2e7d32,color:#10321a
    classDef bad fill:#fdecea,stroke:#c62828,color:#4a0f0f
    class ACC ok
    class Q,R1,R2 bad
```

### 4. The two prediction tasks

**Demand** predicts how many pickups a zone gets in the next hour. The simple baselines copy the count from last week or from the previous hour. **Fare** predicts what a trip costs from where it starts and ends. Lower error is better; the served model is highlighted.

```mermaid
flowchart LR
    DF["Inputs<br/>pickups 1h, 24h and 168h earlier,<br/>zone-hour mean, hour, weekday"] --> W["Weekly baseline<br/>test MAE 3.680"]
    DF --> P["Previous-hour baseline<br/>test MAE 4.494"]
    DF --> L["Linear regression, served<br/>test MAE 3.499"]
    DF --> G["Gradient-boosted trees<br/>test MAE 3.768"]

    classDef served fill:#0f6b7a,stroke:#0b4f5a,color:#ffffff
    class L served
```

```mermaid
flowchart LR
    FF["Inputs<br/>pickup zone, drop-off zone,<br/>calendar fields for the regression"] --> RM["Route median from 2023, served<br/>test MAE 2.952 USD"]
    FF --> LR["Linear regression<br/>test MAE 6.333 USD"]

    classDef served fill:#0f6b7a,stroke:#0b4f5a,color:#ffffff
    class RM served
```

The simple route-median rule is the best fare model: it is a lookup of the typical 2023 fare for each pickup and drop-off pair, not a trained model.

### 5. What happens in the demo

The dashboard never trains anything. It asks the API, and the API reads the saved results and models.

```mermaid
sequenceDiagram
    actor U as User
    participant S as Streamlit dashboard
    participant A as FastAPI service
    participant F as Saved model artifacts
    U->>S: Pick a zone and a day in Feb 2024
    S->>A: GET /fullspan/demand/day
    A->>F: Read held-out predictions
    A-->>S: Actual vs predicted vs baselines
    U->>S: Pick pickup and drop-off zones
    S->>A: POST /fullspan/fare/estimate
    A->>F: Look up the 2023 route median
    A-->>S: Estimated fare
    U->>S: Change recent counts in Live prediction
    S->>A: GET /fullspan/demand/live
    A-->>S: Linear model recomputed from exported weights
```

### 6. Prototype and future work: streaming replay

A separate Kafka + Spark Structured Streaming prototype replays one January 2024 forecast. It uses the earlier January models, is not connected to the dashboard, and is not part of the final results. Replaying the final models is future work ([D-014](docs/DECISIONS.md#d-014--final-scope-full-span-batch-models)).

```mermaid
flowchart LR
    EV["Held-out trip events"] -.-> K["Kafka topic"]
    K -.-> SS["Spark Structured<br/>Streaming aggregation"]
    SS -.-> SC["Frozen demand<br/>model scoring"]
    SC -.-> FV["Forecast vs actual"]

    classDef proto fill:#f3eefb,stroke:#7e57c2,color:#2d1b4e,stroke-dasharray: 5 5
    class EV,K,SS,SC,FV proto
```

## Retraining (future work)

Scheduled and manual retraining, 12-month rolling windows, Model Management and candidate activation were **dropped from the final scope** by [D-014](docs/DECISIONS.md#d-014--final-scope-full-span-batch-models) and are future work. The earlier design is kept below as history.

Demand and fare versions/activation are independent. Every three months,
or through **Train candidate**, the same background pipeline trains a candidate
from scratch using 12 complete validated months and evaluates on a later
complete month. The current model continues serving. A **Model Management**
page will show dates, job status and comparisons; authorized operators may
use **Activate candidate** only after agreed checks pass. Activation must
reload running consumers, retain prediction version attribution and support rollback.

These were accepted plans under [D-006](docs/DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining), now superseded,
and were never working capabilities. Coverage, tuning/test separation, job records,
controls and unresolved mechanisms are authoritative in the
[retraining contract](docs/CONTRACTS.md#retraining-and-model-lifecycle).

## Technology stack

- Python 3.12, PySpark 3.5.6 and Spark MLlib in a Docker pipeline image
- Kafka (Confluent 7.8.0) and Spark Structured Streaming for the isolated replay
- FastAPI and Uvicorn, Streamlit, MLflow 3.18.0
- Docker Compose; a GitHub Actions workflow runs the unit tests (`.github/workflows/tests.yml`; passing on `main`)

Dependencies are pinned in `pyproject.toml` and hash-checked lock files in `requirements/`: the
pipeline (`requirements/pipeline.lock`), API (`requirements/api.lock`), dashboard
(`requirements/ui.lock`), MLflow (`requirements/mlflow.lock`), MLlib runs
(`requirements/demand-model.lock`) and notebook (`requirements/notebook.lock`).

## Team ownership

| Area | Primary owner |
|---|---|
| Data foundation, Kafka replay, streaming aggregation, and integration | Timothy |
| Demand features/modeling, streaming scoring, MLflow, and API serving | Kaushik |
| Fare modeling, dashboard refresh/replay visualization, and user setup docs | Tramy |

The authoritative [ownership details](docs/PROJECT.md#ownership) define
component responsibilities and shared expectations.

## Repository guide

The full file-by-file map, including which code is final and which is earlier pilot work, is [docs/REPO_MAP.md](docs/REPO_MAP.md). `compose.yaml` and `pyproject.toml` stay at the root; the other Compose files and every lock file are in folders.

| Path | Purpose |
|---|---|
| src/taxi_intelligence/ | Ingestion, processing, features, models, replay, serving, dashboard and MLflow import |
| requirements/ | Hash-checked dependency lock files (`pipeline`, `api`, `ui`, `mlflow`, `demand-model`, `notebook`, `build`) |
| docker/ | Dockerfiles, `compose.notebook.yaml`, `compose.replay.yaml` and the replay resolver |
| configs/ | Versioned source manifests and validation contracts |
| tests/unit/ | Focused unit and fixture tests |
| pipelines/ | Notebook execution helper |
| [docs/](docs/REPO_MAP.md) | Shared project context and technical documentation |
| [docs/handoffs/](docs/START_HERE.md) | Dated component handoffs, indexed from Start Here |
| [docs/worklogs/](docs/worklogs/README.md) | Task evidence |
| [notebooks/](notebooks/README.md) | Executed ingestion results, tables/charts and exploration conventions |
| [data/](data/README.md) | Local data guidance; contents are Git-ignored |
| [artifacts/](artifacts/README.md) | Generated model and result guidance; contents are Git-ignored |
| [reports/final/](reports/final/) | Final IEEE-format report (.docx), its figures and the scripts that build them |

## Getting started

For the final models, follow [Runbook: full-span models](docs/RUNBOOK.md#full-span-models-final). The earlier January demo and its checksum-verified bundle are in the [Runbook](docs/RUNBOOK.md#teammate-demo-and-reproduction), together with the separate API, UI and MLflow environments.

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

The final dataset is the 14 monthly Yellow Taxi files from 2023-01 to 2024-02: 736,054,543 bytes of Parquet,
1,192,909,039 bytes of uncompressed column chunks, and 6,371,884,792 bytes decoded in memory. Measures and
per-month counts are in [Final results §1](docs/FINAL_RESULTS.md#1-dataset). The earlier January and February
2024 record (100,310,925 bytes of Parquet; 158,338,390 bytes of uncompressed column chunks) is in
[size and remaining work](docs/START_HERE.md#size-and-remaining-work). See the
[verified assignment summary](docs/PROJECT.md#assignment-requirements-and-deliverables)
and [original proposal versus current scope](docs/PROJECT.md#source-authority-and-proposal-differences).
The original proposal is historical evidence; [D-014](docs/DECISIONS.md#d-014--final-scope-full-span-batch-models)
is the current scope authority.
