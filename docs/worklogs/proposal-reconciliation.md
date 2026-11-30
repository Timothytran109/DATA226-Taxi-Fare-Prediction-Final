# Original proposal and current scope authority

- Date: 2026-11-29.
- Task: `proposal-reconciliation`; no issue or PR supplied.
- Owner: Codex assisting the team.
- Purpose: identify `project-proposal.pdf` as the original historical proposal, document differences, and preserve later accepted scope.
- Starting branch/commit: `main`, `621f645fcc642697d43070c4dce48128c9e9953b`.
- Working tree: existing modified `.gitignore`/README and untracked project scaffolding/documentation; preserve unrelated work. Captured hashes of visible project files before editing.
- Scope: documentation only; preserve both reference PDFs, accepted Kafka/streaming and three-month retraining, code and executable configuration. No installs, commits or pushes.

## Plan and acceptance criteria

Read AGENTS and required context, review the newly available proposal/guidelines, document source roles and proposal/current-design differences, reconcile stale source-availability notes, and validate links plus unchanged scope/source files. Keep current details authoritative in Project/Decisions and Contracts. Do not rewrite historical logs or the original proposal.

## Investigation milestone

- Read the required project/playbook/architecture/contracts/status/decisions and worklog context. Both source PDFs now exist under `docs/references/`; earlier logs correctly described their absence at those tasks.
- Used installed `pdftotext -layout` on both complete PDFs. Proposal: two pages, DATA 228 heading, initially 2019–2025, optional streaming, no defined quarterly candidate lifecycle, and an overly rigid reading of the size guidance. Guidelines: DATA 226, meaningfully large data with approximate 10 GB guidance, five required system areas, originality, sustained collaboration, report/table/diagram requirements and demo deliverables.
- PDF reading skill applied. No PDF content will be changed. The new source evidence updates provenance/requirements verification, not accepted scope.

## Decisions and unresolved work

User explicitly accepts the proposal as original historical evidence, not current scope authority. D-005/D-006 and accepted Project/Contracts content retain authority for committed streaming and scheduled/manual retraining. Originality, final dataset coverage/size, technical contracts and numerical acceptance checks remain unresolved. Instructor direction-change notification is a guideline requirement; whether notification occurred is not established.

## Changes and verification

### Documentation milestone — 2026-11-29

- Updated `docs/PROJECT.md` with source authority, a proposal/current-position comparison table and requirements verified against the guidelines. Recorded streaming as committed, every-three-month retraining as a later accepted addition, and period/feature/size discrepancies without replacing current design with the proposal.
- Added accepted D-007 in `docs/DECISIONS.md` and a source-context note; earlier decision records retained unchanged. Reconciled stale source-unavailable statements in `docs/STATUS.md` and the README source pointers. No changes to accepted Contracts/Architecture, previous task logs or the reference PDFs.
- Reviewed both PDFs' complete extracted text using installed `pdftotext -layout`. Rendered both complete two-page PDFs with installed `pdftoppm -r 65 -png` into an operating-system temporary review directory and visually inspected all four pages. Confirmed headings, proposal optionality/initial dates/size wording, and assignment source requirements. No external linked pages were browsed, dependencies installed or PDFs edited.

### Verification milestone — 2026-11-29

- In-memory Python check over visible Markdown files: **PASS**, 21 nonempty UTF-8 files, all 159 relative links/heading fragments resolved, final newlines, balanced fences and no trailing whitespace. Source PDF links resolve to unchanged local files. Current source/scope assertions passed; no current supplied-context-only/unavailable-source claim remains in README, Project or Status.
- `git diff --check`: **PASS**. This tracked check is supplemented by Python checks for untracked docs.
- SHA-256 baseline comparison: **31/31 non-Markdown files unchanged**, including both PDFs and all code/configuration/scaffolding. Four existing Markdown files updated, this worklog added, no removals. Contracts, Architecture and all earlier worklogs unchanged.
- Verified that removing only the added D-007 record and source-context paragraph from Decisions reproduces its pre-task SHA-256 hash; all earlier decision records, including D-005/D-006, are preserved byte for byte.
- No runtime tests, data jobs or service starts; source review does not validate runtime capabilities. No commits or pushes.

## Handoff

Documentation complete. No blocker or missing source document prevents this reconciliation. Current scope remains committed Kafka historical replay/Spark Structured Streaming plus the independently versioned scheduled/manual retraining lifecycle; no scope was reverted.

Follow-up: record instructor direction-change notification evidence, complete originality/prior-work review, and resolve data eligibility/coverage and technical contracts under the accepted design. Notification/approval, selected dataset size/period, numerical acceptance thresholds and working implementation are not claimed.

Branch/commit remain `main` at `621f645fcc642697d43070c4dce48128c9e9953b`. No application code, executable configuration, dependencies, commits or pushes changed. This worklog becomes shared only through the team's later review/commit/push workflow.
