# Shared assistant instructions

Start here for any coding assistant working in this repository. These instructions guide behavior; they do not enforce checks or guarantee that a tool automatically reads them. Repository documents are shared project memory. Private chats supplement that record and do not establish accepted team decisions.

## Read before work

Start with [Teammate Start Here](docs/START_HERE.md) for current evidence and the [demo runbook](docs/RUNBOOK.md#teammate-demo-and-reproduction). Use the [repository map](docs/REPO_MAP.md) to find files; it lists where the lock files and Compose files moved on 2026-12-03.

1. [Project](docs/PROJECT.md): scope, ownership, requirements, success criteria.
2. [AI playbook](docs/AI_PLAYBOOK.md): engineering and evidence standards.
3. [Architecture](docs/ARCHITECTURE.md): accepted direction and open design choices.
4. [Contracts](docs/CONTRACTS.md): agreed boundaries and proposals.
5. [Status](docs/STATUS.md): locally verified maturity and next milestones.
6. Relevant accepted [decisions](docs/DECISIONS.md).
7. Assigned issue and [task worklog](docs/worklogs/README.md); create a worklog before implementation if absent.

## Bounded task workflow

Read context → inspect → plan → implement → verify → repair → document → submit for review.

- Inspect branch, commit, working tree, and relevant code before editing. Preserve unrelated and uncommitted work. Stay within the assigned scope; use functional folder names.
- Record a short plan and acceptance criteria in the worklog. Confirm dependencies and component ownership from the project document.
- Identify discrepancies between code, documents, and the task. Pause dependent work when resolution requires a consequential shared decision; record the question and continue independent authorized work. Mark unresolved details proposed or TBD.
- Implement deterministic pipeline code. Assistants support development, investigation, and review; do not introduce a master-agent service, multi-agent framework, or autonomous merge workflow.
- Run relevant, proportionate checks. Record exact checks and actual outcomes; do not invent successful runs, data sizes, or model scores. Do not fix failures by weakening acceptance criteria or deleting meaningful checks.
- Use up to three unsuccessful repair cycles per failing check or blocker unless the task specifies another limit. Then record the failure, evidence, attempted fixes, owner/dependency, and next step; stop dependent work.
- Update affected contracts, decisions, status, runbook, and the task worklog as warranted. Keep each fact in its authoritative document and link elsewhere.
- Submit changes for teammate review through the team's task branch/PR workflow when authorized. Do not automatically commit, push, merge, or deploy; honor the user's authorization.

## Coordination and handoff

Each component owner provides its tests, documentation, experiment records, and compatibility fixes. Integration ownership does not transfer every component's implementation or repair to Tim. Propose shared contract changes and coordinate with affected owners before treating them as accepted.

The final project scope is [D-014](docs/DECISIONS.md#d-014--final-scope-full-span-batch-models): batch models trained on 2023, validated on January 2024 and tested on February 2024. The [replay/streaming direction](docs/DECISIONS.md#d-005--committed-historical-replay-and-streaming) is a working January 2024 prototype and is **future work** for the final models, not committed scope; scheduled/manual retraining ([D-006](docs/DECISIONS.md#d-006--scheduled-and-manual-candidate-retraining)) is dropped and also future work. If that work is resumed, follow the batch-first order and the unresolved [streaming contracts](docs/CONTRACTS.md#historical-replay-and-streaming-contracts); scope acceptance does not establish runtime readiness. Tim and Kaushik would jointly define the aggregation-to-scoring boundary, while retaining responsibility for their own components.

Read or create the worklog before implementation and update it after meaningful implementation, investigation, or verification milestones. Record what changed and why, checks run and outcomes, accepted decisions versus proposals/assumptions, blockers, and next steps. Never record credentials, sensitive data, or invented evidence. Record milestones, not every file read or shell command.

The task worklog is also the handoff; follow its [format](docs/worklogs/README.md). Include relevant documentation and the worklog in the related PR, and provide the worklog path in the final response. Worklogs become shared only when committed and pushed. No separate handoff system is required.
