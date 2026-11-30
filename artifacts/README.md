# Generated models, metrics, and experiments

This directory is a local placeholder for generated model, preprocessing, metric, plot, and experiment artifacts. Storage layout, formats, retention, sharing, and retrieval remain proposed/TBD until implemented and reviewed. MLflow is the accepted tracking direction; no tracking server, registry service, backend store, or shared artifact store is assumed to exist.

For each usable artifact, retain traceability to:

- Source/derived data identity, selected coverage, quality exclusions, and feature contract.
- Configuration, chronological split policy, fitted preprocessing, parameters, and random seeds where applicable.
- Code revision and relevant environment/runtime dependencies.
- Baseline/model metric definitions and values actually measured, with units and evaluation coverage.
- MLflow run/artifact references once available; never invent run IDs.
- Model owner, known limitations, and loading/inference verification evidence.

Keep feature order/types and training/inference transformations consistent. Agree the [model handoff contract](../docs/CONTRACTS.md#model-and-evaluation-handoff) with serving consumers and verify a small reload/prediction before integration.

Generated artifacts should stay out of Git. Existing root ignore rules exclude contents of `artifacts/` except this README and common local MLflow outputs. Check any newly chosen locations before staging. Record retrieval references and actual checks in the [task worklog](../docs/worklogs/README.md), with verified procedures in the [runbook](../docs/RUNBOOK.md). No models or successful experiment runs were found during documentation bootstrap.
