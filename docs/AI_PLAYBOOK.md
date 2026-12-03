# Engineering playbook

Use [AGENTS.md](../AGENTS.md) for the task loop and work recording. Apply these standards proportionately to a three-person course project. They are review expectations; no automation is implied. [Contracts](CONTRACTS.md) holds agreed interfaces and unresolved semantics.

## Repeatability and configuration

- Keep production pipeline execution in deterministic code. Move stable notebook logic into reusable modules and small documented entry points.
- Keep raw inputs unchanged. Record source selection, checksums, code revision, configuration, and relevant environment details for outputs.
- Define write/rerun behavior before generating shared outputs: replacement, append, partition handling, and interrupted-run recovery must be explicit. Check a small rerun for unexpected duplicates or stale outputs.
- Put configurable paths, selected periods, split windows, and model settings in the agreed configuration mechanism. Do not hard-code personal machine paths or secrets. Do not invent dependency versions or silently select new infrastructure.
- Document prerequisites and commands in the [runbook](RUNBOOK.md) only after implementation and checks support them. Record where a command was tested and its limits.

## Schemas and data quality

- Validate source schema and coverage before processing; normalize known differences explicitly. Unexpected fields/types or missing files require a recorded disposition, not silent coercion or silent omission.
- Define grain, fields/types, nullability, units, ranges, temporal meaning, and provenance in the contract. Do not invent a reliable natural trip primary key.
- Do not blindly deduplicate identical-looking trips. Establish evidence and an approved duplicate policy first; count and explain any removals.
- Preserve a reconciliation of input, retained, rejected, and excluded rows with reasons. Avoid recording sensitive row-level data in logs.
- Check join cardinality, lookup uniqueness, unmatched records, and before/after row counts. A plausible aggregate does not prove a join is correct.
- Distinguish missing source coverage from genuine zero pickups. Define timezone and daylight-saving treatment before constructing temporal datasets or lags.

## Features, modeling, and leakage

- Define the target and when each feature is available for the intended prediction. Agree forecast issue time, target interval, and available lag history before building demand features.
- Fit learned preprocessing only on training data; keep transformations consistent at training and inference. Preserve feature order/types and fitted preprocessing in the model handoff.
- Evaluate chronologically; define train/validation/test boundaries, handle overlapping windows, and ensure future records cannot enter lag/rolling features or model selection. Keep test data out of tuning.
- Compare each task against simple baselines chosen with the team. Record metric definitions, units, split coverage, and limitations. Do not invent scores or assume a complex model is better.
- Define whether fare means base fare or another amount. Actual post-trip distance is not automatically available pre-trip; either exclude unavailable inputs or explicitly agree a different prediction scenario.
- Interpret observed pickup predictions as trip activity, not direct estimates of unmet demand or available supply.

## Spark and resource use

- Use Spark DataFrame/SQL transformations for scalable processing. Avoid collecting full datasets to the driver; bound inspection samples and small results.
- Inspect partitions, joins, shuffles, and execution evidence when performance is a problem. Cache only reused data when evidence supports the memory cost, and release it when appropriate.
- Choose SQL constructs, partitioning, broadcast joins, and optimization based on semantics, data size, and measurements. Do not apply blanket caching or optimization rules.
- Develop and verify on a small subset before expanding; record the scale actually tested.

## Historical replay and streaming

- Kafka replay and Spark Structured Streaming are committed under [D-005](DECISIONS.md#d-005--committed-historical-replay-and-streaming). Build the batch/model foundation first, then integrate the replay path. Use [Contracts](CONTRACTS.md#historical-replay-and-streaming-contracts) before selecting event schemas, time policies, state/recovery, or scoring interfaces.
- Replay held-out chronological events. Distinguish simulated availability, event time, forecast issue time, and wall-clock processing time. Historical access to completed records does not make future fields available earlier in replay. Pickup forecasting must not require post-trip fields at pickup time.
- Replay updates features and invokes the fixed active demand model/preprocessing at defined simulated forecast times; it does not fit or activate models. Retraining is future work ([D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)); if resumed, it follows the [lifecycle design](CONTRACTS.md#retraining-and-model-lifecycle). Do not require numerical predictions to change with every input update.
- Review lag initialization, source completeness, watermarks/late events, and window completion for leakage. Compare predictions with actuals for matching target hours only, under agreed completeness/revision rules.
- Define and test event identity, duplicate disposition, replay/reset behavior, checkpoint recovery, and output write semantics together. Do not blindly remove identical-looking trips or promise end-to-end exactly-once behavior without an end-to-end design and verification.
- Tim and Kaushik jointly review aggregation-to-scoring compatibility; Tramy reviews retrieval/refresh for replay visualization. Label the dashboard **Historical replay — live processing**. Proposed demo criteria are in [Project](PROJECT.md#proposed-demo-acceptance-criteria--pending-team-review), not established check results.

## Logging, experiments, and artifacts

- Log stage, run identifier, selected coverage, row counts, quality outcomes, durations, output locations, and actionable errors where relevant. Never log credentials or sensitive data.
- Each member logs their own experiments with MLflow once implemented: data/config/code identity, feature definition, split policy, parameters, baseline/model metrics, environment, and artifact references.
- Until MLflow works, mark tracking as pending; do not invent run IDs. Follow the [artifact guidance](../artifacts/README.md) for handoff traceability.
- If retraining work is resumed (future work under [D-014](DECISIONS.md#d-014--final-scope-full-span-batch-models)), apply the [lifecycle design](CONTRACTS.md#retraining-and-model-lifecycle): validate full coverage and both models' evaluation lineage, isolate tuning/final test data, record all attempts including failures, gate manual activation on agreed checks, verify actual consumer reload, and preserve prediction version attribution. Do not fabricate failed-run artifacts, shorten windows silently, or treat aggregate improvement or an alias update as sufficient evidence.

## Tests and evidence

- Use small fixtures for schema drift, null/invalid records, join cardinality, time boundaries, missing coverage versus zeros, lag availability, and preprocessing consistency as the component warrants.
- Use small integration checks for accepted producer/consumer contracts and API/UI behavior. Test rerun behavior where outputs are written.
- For streaming implementation, include bounded fixtures for simulated-time field availability, lag warm-up, late/out-of-order events, duplicates, checkpoint restart, replay reset, and matching forecast/actual target hours as the agreed design warrants. Keep this documentation task free of runtime execution.
- Keep CI lightweight and independent of full-data processing or external services where practical. A prose requirement is not an implemented CI check.
- Run checks relevant to the change and required acceptance criteria. For documentation-only changes, check required files, links, factual claims, and templates; do not run full data jobs or unrelated application tests.
- Record checks actually run, outcomes, scope, and untested paths in the worklog. Follow the bounded repair loop in [AGENTS.md](../AGENTS.md).

## Collaboration and handoff

Use task branches, scoped issues, and reviewable PRs. Component owners fix issues originating in their components and coordinate interface changes with consumers. Record decisions in [Decisions](DECISIONS.md), contracts in their authoritative document, and task progress/handoff in the [worklog](worklogs/README.md). Include documentation and worklog updates in the related PR. No assistant may substitute a private chat for an accepted team record.
