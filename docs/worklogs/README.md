# Task worklogs and handoffs

Use one worklog per task. A worklog is the task's progress record and handoff; do not create a separate competing handoff system. Current component handoffs are indexed from [Teammate Start Here](../START_HERE.md). Preserve dated worklogs and link follow-up evidence. Older logs name files by their pre-2026-12-03 paths (for example `requirements.lock`, `compose.replay.yaml`); the [old-to-new table](../REPO_MAP.md#moved-files-old-path--new-path) maps them to the current locations.

## Naming and lifecycle

- With an issue: `<issue-number>-<short-description>.md`.
- Without an issue: use a descriptive identifier, such as [documentation-bootstrap.md](documentation-bootstrap.md); do not invent issue or PR numbers.
- Read an existing task worklog or create one before implementation. Record initial context and plan, then update after meaningful investigation, implementation, or verification milestones and before handoff.
- Record milestones, not every file read or command. Include the log and relevant documentation with the related PR, and link its path in the final response.
- Logs become shared only when committed and pushed. Updating a local file does not notify teammates. Do not automatically commit after each action.

## Required fields

Use these headings or an equivalent clear structure:

1. **Identity and starting state:** task/issue, date, owner, purpose, scope, branch, commit, relevant working-tree changes. Link an actual PR only if one exists.
2. **Plan and acceptance criteria:** intended result, dependencies, inputs/outputs, affected owners, and checks.
3. **Milestones and changes:** what changed, why, and affected files/contract boundaries.
4. **Verification evidence:** exact checks actually run, outcomes, environment/scale where relevant, failures and repairs, and what was not tested.
5. **Decisions and assumptions:** distinguish accepted decisions (link records), proposals, and assumptions; do not establish shared policy privately in a log.
6. **Blockers and unresolved questions:** evidence, attempted repairs (up to the shared limit), owner/dependency, and what would unblock work.
7. **Handoff and next steps:** completion state, limitations, remaining actions, and relevant artifact/document links.

Never record credentials, sensitive data, invented results, fictional issue/PR numbers, or unperformed checks. Use [AGENTS.md](../../AGENTS.md) for the shared workflow and [Decisions](../DECISIONS.md) for accepted team choices.
