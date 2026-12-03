# Exploration notebooks

## January ingestion results

Open [01_ingestion_results.ipynb](01_ingestion_results.ipynb) to review compact executed tables, a five-trip preview and two charts. It recomputes raw observations, reuses pipeline inspection/metadata code, and labels saved acquisition/reuse/inspection evidence separately. Its validation section independently reads/verifies the published accepted/quarantine datasets and displays the contract report with bounded previews; it does not publish or silently rerun processing. Nothing is downloaded automatically and raw files/receipts are mounted read-only.

Supported execution: Docker Desktop Linux containers and Compose v2, with the canonical file/receipt acquired using the [ingestion runbook](../docs/RUNBOOK.md#one-month-tlc-ingestion), and the official zone reference plus published validation batch produced using the [processing runbook](../docs/RUNBOOK.md#january-trip-validation-and-processing). From the repository root in PowerShell, stop if any command exits nonzero:

```powershell
docker compose build pipeline
docker compose -f docker/compose.notebook.yaml build
docker compose -f docker/compose.notebook.yaml run --rm notebook
```

The optional image adds a Python kernel, NBClient/NBFormat and Matplotlib; no Jupyter web service is started. Open saved outputs in VS Code/Jupyter, or rerun headlessly with the commands above. It does not add notebook dependencies to the production image. `requirements/notebook.in` records direct tool pins and `requirements/notebook.lock` pins/hashes the complete Linux amd64/Python 3.12 closure (pip dry-run JSON report was used for resolution). Production dependency/build locks remain unchanged. Other architectures require validation or a separate lock; the optional Compose service selects linux/amd64.

Both working-directory modes are supported. To execute with the kernel starting in `notebooks/`:

```powershell
docker compose -f docker/compose.notebook.yaml run --rm notebook python /workspace/pipelines/execute_notebook.py --cwd notebooks
```

`execute_notebook.py` clears stale outputs before running, stops on errors and saves the current run/error without inventing later outputs. Only the notebook directory is writable; data, source manifests and execution helper are read-only mounts. No source mount hides the installed package. Headless runs retain tables and PNG charts in the tracked notebook; temporary resolution/audit outputs belong under ignored artifacts/data or OS temp. Each run uses bounded local Spark resources and stops its session. Missing data/dependencies produce explicit errors; no historical/sample fallback is used for computed results. Historical JSON may be absent on another teammate's machine and will be labelled unavailable.

The optional Dockerfile builds on `data-226-final-project-pipeline:latest`, the normal Compose image name in this repository. If using a custom Compose project name, set `PIPELINE_IMAGE` to its built pipeline image before the optional build. See [task evidence](../docs/worklogs/ingestion-results-notebook.md).

Use notebooks for bounded source inspection, exploratory analysis, feature investigation, and explainable figures. Identify purpose/owner, data coverage and provenance, configuration, expected runtime scope, and dependencies. Develop on small subsets; do not collect full Spark datasets into driver memory for convenience.

Keep notebooks understandable in execution order and verify reproducible execution before relying on their outputs. State which results were actually produced. Move finalized cleaning, feature, training, and inference transformations into reusable modules under `src/taxi_intelligence/` and documented pipeline entry points. Avoid maintaining conflicting notebook and production implementations.

Do not commit credentials, sensitive records, large embedded data, or large generated outputs. Clear unnecessary outputs before review; retain only small, useful evidence or figures with traceable inputs. Record relevant investigation and findings in the [task worklog](../docs/worklogs/README.md).

Follow the [playbook](../docs/AI_PLAYBOOK.md) and accepted [contracts](../docs/CONTRACTS.md), particularly time semantics, leakage prevention, and feature availability. See [Status](../docs/STATUS.md) for verification scope.
