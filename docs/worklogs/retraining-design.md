# Accepted retraining design

- Date: 2026-11-29.
- Task: `retraining-design`; no issue or PR supplied.
- Owner: Codex assisting the team; existing component ownership remains in [Project](../PROJECT.md#ownership).
- Purpose/scope: record accepted scheduled/manual candidate training, evaluation, activation, rollback, and dashboard behavior in documentation only.
- Starting branch: `main`.
- Starting commit: `621f645fcc642697d43070c4dce48128c9e9953b`.
- Working tree: existing modified `.gitignore` and README plus untracked scaffolding/documentation. Preserve all unrelated work; no code, dependency, executable configuration, commit, or push changes.
- Baseline: captured SHA-256 hashes of 48 visible project files, excluding Git internals and the ignored local environment, before editing.

## Plan and acceptance criteria

1. Read AGENTS and required context; inspect current docs and runtime maturity.
2. Keep authoritative lifecycle details in Contracts, link summaries elsewhere, and update architecture/diagram, status, runbook, and accepted decisions.
3. Reconcile fixed-model replay with separate retraining; retain historical records and explicitly supersede only replaced guidance.
4. Validate relative links, diagram structure, scope consistency, whitespace, and unchanged non-documentation files. Record actual evidence and handoff.

Accept when every requested behavior is recorded as accepted design, infrastructure/threshold decisions stay TBD, and no runtime success or invented artifact is claimed.

## Investigation milestone

Read AGENTS, Project, AI Playbook, Architecture, Contracts, Status, Decisions, worklog guidance, README, Runbook, artifact guidance, and relevant prior worklog context. All requested documents exist. No assigned issue exists. The code packages and executable directories remain empty/placeholder scaffolding. Found stale blanket retraining exclusions and unspecified promotion rules in current guidance; historical records will be retained with supersession notes.

## Decisions and assumptions

The user's retraining design is accepted under [D-006](../DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining), independent of the proposed replay demo criteria. The [lifecycle contract](../CONTRACTS.md#retraining-and-model-lifecycle) distinguishes accepted behavior from unresolved scheduler/worker/persistence/authorization mechanisms and numerical checks. Existing component ownership remains; new execution-infrastructure ownership needs team assignment.

## Changes and verification

### Documentation milestone — 2026-11-29

- Updated eight existing documents: `README.md`, `docs/PROJECT.md`, `docs/ARCHITECTURE.md`, `docs/CONTRACTS.md`, `docs/DECISIONS.md`, `docs/STATUS.md`, `docs/RUNBOOK.md`, and `docs/AI_PLAYBOOK.md`. Added this task worklog. AGENTS and unrelated documentation remain unchanged.
- Centralized independent versions, scheduled/manual requests, coverage, evaluation/acceptance, MLflow/job records, activation/reload/rollback and Model Management behavior in Contracts. Other documents summarize/link that authority; no worker, scheduler, queue, database, registry or authorization implementation was selected.
- Recorded accepted D-006 dated 2026-11-29; marked D-005 accepted in part with an explicit partial supersession note while retaining its original text and replay commitments. Previous decision records and task worklogs remain historical evidence.
- Expanded the system diagram with planned dates, shared background execution, incumbent/candidate comparison, manual gate, verified per-task reload and rollback. Reconciled replay guidance with fixed active-model inference and separate retraining; kept ongoing-replay activation coordination TBD.
- Kept Status/Runbook explicit that lifecycle components are unimplemented. Documented pending operator procedures and verification expectations without inventing executable commands or results. Reduced-data demo training is only a possible labelled proposal, never a silent waiver of the full window/evaluation design.

### Verification milestone — 2026-11-29

- In-memory Python validation over `rg --files --hidden -g *.md -g !.git -g !.venv/**`: **PASS**, all 20 Markdown files nonempty/readable as UTF-8, all 143 repository-relative links/heading fragments resolve after handoff updates, final newlines present, balanced fences and no trailing whitespace.
- Mermaid structural subset check: **PASS**, one `flowchart LR` block, 28 consistently labelled nodes and 36 matched directed edges, with no undefined endpoints. This validates the simple node/edge form used here, not full renderer/parser compatibility. `where.exe node` and `where.exe mmdc` found neither executable on PATH. No dependency installed and no full render claimed.
- Automated accepted-lifecycle concept checks: **PASS**, key coverage, scheduling, job-state, control, authorization, comparison, artifact, reload, concurrency and rollback expectations present in Contracts. D-006/date and D-005 partial-supersession checks passed; current guidance contains no blanket retraining exclusion.
- Ran `rg -n -i` searches for retraining, fixed-model, promotion, activation and test/replay guidance; reviewed relevant current passages and preserved historical statements with supersession context. Reviewed the accepted request against the lifecycle section, especially full eligible windows, shared unseen evaluation, tuning/final period separation, checks remaining TBD, real-calendar scheduling and no inferred runtime capability.
- `git diff --check`: **PASS**, tracked whitespace check; Python whitespace/link validation covers untracked docs too.
- SHA-256 comparison against the 48-file baseline: **29/29 non-Markdown project files unchanged**; eight existing Markdown files updated, one new worklog, no files removed. Both prior task worklogs and AGENTS unchanged.
- Branch/commit remain `main` at `621f645fcc642697d43070c4dce48128c9e9953b`. No runtime tests, data processing, model training/scoring, service startup, installed dependencies or executable configuration changes; no commits or pushes.

## Handoff

Documentation complete; no requested documents missing and no documentation blocker. Application behavior remains unimplemented and unverified. The initial subset-first development plan remains valid, but does not shorten the accepted retraining window. Original assignment, source-coverage and originality questions remain open.

Remaining technical decisions: calendar anchor/timezone/missed runs; data completeness/validation and exact reserved final dates; metrics, numerical thresholds and zone-level regression limits; worker/dispatch/scheduler, job/MLflow/prediction persistence and API schemas; authorization; same-model concurrency/idempotency/recovery; displayed-plan revalidation; version-switch confirmation, in-flight/partial reload failure and rollback; retention; coordination with active replay; dashboard status refresh; infrastructure ownership. Do not declare eligibility before checks are agreed and verified, or report clean comparison when model lineage is unknown.

Suggested implementation issues (proposed titles; no issue or PR numbers):

1. **Define eligible windows and protected evaluation data.** Model owners with Tim/data support: validate the full default 12-month-plus-evaluation plan, coverage/lineage and no-shortening behavior; reserve final test/replay dates; document calendar and earlier tuning boundaries.
2. **Agree candidate acceptance checks.** Demand/fare owners and reviewers: select metrics, numerical/zone regression criteria and missing/failing-result rules. Verify candidate/current evaluation uses the same later data unseen by both, and that lower overall error alone cannot approve activation.
3. **Build the shared background candidate pipeline and attempt records.** Model owners plus execution owner (to be assigned): from-scratch task training, snapshot/code/config/MLflow lineage, failed-run records without invented artifacts, same-model concurrency guard, promptly returned job IDs and durable status. Select worker/scheduler/persistence mechanisms explicitly before implementation.
4. **Implement independent authorized activation, reload and rollback.** Serving/scoring and model owners: manual passing-check gate, actual selected-version/preprocessing reload confirmation, current-model continuity during training, prediction attribution, retained prior versions and failure/recovery checks. Agree authorization enforcement and deliberate activation during replay.
5. **Build Model Management and schedule integration.** Tramy for UI, Kaushik for API/MLflow integration, scheduler/execution owner TBD: task selection, planned dates before submission, job states, comparison/check results, active/candidate versions and operator controls. Verify shared scheduled/manual behavior and real-calendar cadence; separately label any proposed reduced-data demo or historical simulation.

No commits or pushes were performed. This worklog and changes become shared only through the team's later review/commit/push workflow.
