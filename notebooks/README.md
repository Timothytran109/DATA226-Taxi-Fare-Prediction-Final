# Exploration notebooks

Use notebooks for bounded source inspection, exploratory analysis, feature investigation, and explainable figures. Identify purpose/owner, data coverage and provenance, configuration, expected runtime scope, and dependencies. Develop on small subsets; do not collect full Spark datasets into driver memory for convenience.

Keep notebooks understandable in execution order and verify reproducible execution before relying on their outputs. State which results were actually produced. Move finalized cleaning, feature, training, and inference transformations into reusable modules under `src/taxi_intelligence/` and documented pipeline entry points. Avoid maintaining conflicting notebook and production implementations.

Do not commit credentials, sensitive records, large embedded data, or large generated outputs. Clear unnecessary outputs before review; retain only small, useful evidence or figures with traceable inputs. Record relevant investigation and findings in the [task worklog](../docs/worklogs/README.md).

Follow the [playbook](../docs/AI_PLAYBOOK.md) and accepted [contracts](../docs/CONTRACTS.md), particularly time semantics, leakage prevention, and feature availability. No notebooks or verified notebook procedures currently exist; see [Status](../docs/STATUS.md).
