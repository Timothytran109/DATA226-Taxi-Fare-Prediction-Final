# Committed historical replay and streaming scope

- Date: 2026-11-29.
- Task: `streaming-scope-update`; no issue or PR supplied.
- Owner: Codex assisting the team; component ownership is in [Project](../PROJECT.md).
- Purpose: document the user's accepted scope change making Kafka historical replay and Spark Structured Streaming committed deliverables.
- Scope: documentation only; preserve existing work. No code, dependencies, executable configuration, commits, or pushes.
- Starting branch: `main`.
- Starting commit: `621f645fcc642697d43070c4dce48128c9e9953b`.
- Starting state: `.gitignore` and `README.md` modified; remaining scaffold/docs untracked, as at the previous task. Captured SHA-256 hashes of 47 visible project files, excluding Git internals and the ignored local environment, before editing.

## Plan and acceptance criteria

1. Read AGENTS and its required context, inspect current documentation/code maturity, and find obsolete scope language.
2. Update scope, ownership, architecture, unresolved contracts, status, runbook, and affected engineering guidance. Preserve the old decision and mark it superseded by a dated accepted record.
3. Label demo criteria proposed; preserve fixed-model inference, simulated-time availability, and honest implementation status.
4. Check relative links, Mermaid structure where practical, stale guidance, whitespace, and documentation-only changes; record evidence and implementation handoff.

## Investigation milestone

- Read [AGENTS](../../AGENTS.md), its required project/playbook/architecture/contracts/status/decision context, worklog guidance, prior bootstrap log, README, and runbook. No assigned issue exists. All requested documents exist; no missing requested documents were found.
- Found obsolete stretch/optional language in README, Project, Architecture, and D-002. Demand serving alternatives in Architecture, Contracts, Status, and Runbook need reconciliation with committed streaming inference.
- Source packages are still empty files and executable directories contain placeholders; no runtime implementation was found. Scope acceptance will not be reported as working functionality.
- Neither `node` nor `mmdc` is on PATH. No dependencies will be installed; diagram checks will be structural unless a pre-existing parser is found.

## Decisions, assumptions, and open work

The scope change is accepted directly by the user; see the new record in [Decisions](../DECISIONS.md). Demo acceptance criteria remain proposals pending review. All unresolved streaming semantics/interfaces remain TBD in [Contracts](../CONTRACTS.md). Existing assignment-source and originality questions remain unresolved.

## Changes and verification

### Documentation milestone — 2026-11-29

- Updated nine existing documents: `README.md`, `AGENTS.md`, `docs/PROJECT.md`, `docs/ARCHITECTURE.md`, `docs/CONTRACTS.md`, `docs/DECISIONS.md`, `docs/STATUS.md`, `docs/RUNBOOK.md`, and `docs/AI_PLAYBOOK.md`. Added this task worklog; retained the bootstrap worklog as historical evidence.
- Recorded accepted D-005 using the current task date, 2026-11-29, and marked D-002 superseded with a forward link while preserving its original decision text. Other accepted records remain effective.
- Updated committed scope and component ownership, including Tim/Kaushik's joint aggregation-to-scoring contract, batch-first order, fixed-model inference, separate fare prediction, historical-source label, and proposed demo criteria.
- Expanded architecture and its Mermaid flow; added all requested unresolved replay/time/availability/state/scoring/retrieval/refresh contract boundaries without choosing implementations or promising exactly-once behavior.
- Kept status/runbook explicit that replay, Kafka, streaming, scoring, refresh, and the rest of the runtime are unimplemented/unverified. No executable commands were invented.

### Verification milestone — 2026-11-29

- In-memory Python check over `rg --files --hidden -g *.md -g !.git -g !.venv/**`: **PASS**, 19 nonempty Markdown files, 117 relative links/heading anchors after final handoff updates, UTF-8 readability, final newlines, no trailing whitespace, and balanced fences. This covers untracked documentation too.
- Mermaid structural subset check: **PASS**, one `flowchart LR` block with 19 consistently labelled node IDs and 22 syntactically matched directed edges; no undefined endpoints. This checks the simple node/edge grammar used here, not full Mermaid parser/render compatibility. `where.exe node` and `where.exe mmdc` found neither executable on PATH; no parser was installed and no rendered diagram is claimed.
- `rg -n -i --hidden -g '*.md' -g '!.git' -g '!.venv/**' 'stretch|optional|precomputed|demand demo mode|serving mode|live demand' .`: reviewed matches. Old scope remains only as superseded decision history or worklog investigation/history; other optional wording concerns input fields or explicitly rejects an optional scope designation. Current streaming-driven demand inference is no longer an unresolved scope alternative.
- The initial automated stale-language check also flagged Status's true statement that D-005 supersedes the old designation. Refined it to detect affirmative optional/stretch designations, then reran successfully; manually reviewed the broader search as above.
- `git diff --check`: **PASS**. SHA-256 comparison with the pre-edit snapshot: all **29 non-Markdown project files unchanged**, nine existing Markdown files updated, one worklog added, no files removed. Other existing documentation, including bootstrap history, preserved.
- Manually checked the accepted scope/ownership, fixed-model and no-future-information rules, all 12 unresolved contract topics, proposed-criteria label and contents, exact dashboard label, and absence of runtime success claims against the user's request.
- No runtime tests, data jobs, Kafka/Spark execution, model scoring, service startup, dependency installation, or executable configuration changes. Branch and commit remain the starting values; no commits or pushes.

## Handoff

Documentation update complete. No requested documents were missing. No blocker prevented this task. Full Mermaid rendering remains unverified; all application behavior remains pending implementation.

Remaining decisions are catalogued in [Contracts](../CONTRACTS.md#historical-replay-and-streaming-contracts): Kafka event schema/topic/key/identity; timestamp/timezone/daylight-saving semantics; replay clock/speed/order; field availability; event time/watermarks/late events; window completion and issue time; lag initialization; duplicates/reset; checkpoints/recovery; aggregation-to-scoring interface; prediction storage/API retrieval; dashboard refresh. Original assignment verification, selected coverage, fare target/inputs, and evaluation definitions also remain open. Proposed demo criteria still require team review.

Recommended implementation issues (proposed titles; no issue/PR numbers assigned):

1. **Agree simulated-time and replay-to-scoring contracts.** Tim and Kaushik jointly own the aggregation-to-scoring boundary; Tramy reviews retrieval/refresh. Acceptance: approved contract/decision updates for all open boundaries, held-out coverage/lag context, no-future-information examples, and reviewed demo criteria.
2. **Build batch foundations, evaluated models, and MLflow handoff.** Tim owns acquisition/cleaning/common features; Kaushik and Tramy own their task datasets/models and experiment logging. Acceptance: reproducible small-subset processing, chronological baselines/evaluation, fitted preprocessing and fixed-model artifact traceability. Depends on relevant data/time contracts.
3. **Implement Docker/Kafka historical replay and Spark streaming aggregation.** Tim owns the producer, Kafka/Docker configuration, ingestion and aggregation. Acceptance: bounded held-out event flow, availability/order/late-event checks, observed counts, and agreed reset/checkpoint/recovery evidence. Depends on batch foundations and accepted replay contracts.
4. **Integrate fixed demand scoring and FastAPI retrieval, plus fare inference.** Kaushik owns scoring/API, collaborating with Tim at the aggregation boundary and Tramy for fare model handoff. Acceptance: training/inference consistency, information cutoffs, defined issue/target hours, reload checks, and accepted prediction retrieval/errors; no online retraining.
5. **Build Streamlit refresh, replay visualization, and separate fare interaction.** Tramy owns the UI. Acceptance: exact accepted label, progress/counts, forecast/actual target-hour alignment, stale/reset states and documented limitations against reviewed criteria. Depends on accepted API/retrieval/refresh contracts and bounded integration outputs.
6. **Verify integrated pipelines, CI, and reproducible demo reset.** Tim owns pipeline/CI integration; each component owner fixes originating defects. Acceptance: lightweight checks, documented Docker execution, complete reset/recovery and demo evidence under reviewed criteria; updated inputs trigger scoring without requiring every numerical output to change.

This log and the changed documentation remain local until reviewed, committed, and pushed by the team. No code, service/executable configuration, commits, or pushes were performed in this task.
