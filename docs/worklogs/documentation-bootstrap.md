# Documentation bootstrap

- Task identifier: `documentation-bootstrap` (no issue or PR supplied).
- Date: 2026-11-29.
- Owner: Codex assisting the team; team review pending.
- Purpose: establish shared documentation for NYC Taxi Intelligence, DATA 226.
- Scope: the 18 requested Markdown files; no application or executable configuration changes.
- Starting branch: `main`.
- Starting commit: `621f645fcc642697d43070c4dce48128c9e9953b`.
- Starting working tree: modified `.gitignore` and `README.md`; untracked project scaffolding, including empty documentation and Python package files. Preserve this existing work. No commits or pushes authorized.

## Plan and acceptance criteria

1. Inspect existing files and available source documents.
2. Populate project scope, assistant workflow, architecture, contracts, decisions, status, runbook, directory guidance, and collaboration templates.
3. Check all requested files, relative links, template metadata, factual status, and unchanged code/configuration.
4. Record evidence, unresolved decisions, and the next three issues here.

Accept when all requested documents exist, entry points link to authoritative context, planned capabilities are distinguished from verified work, and this task changes only documentation.

## Milestones and evidence

### Initial investigation — 2026-11-29

- Read the supplied request, populated README, and all requested existing documents; all except README were empty. Existing `AGENTS.md` contained no instructions.
- Inspected branch, commit, working tree, tracked file list, repository inventory, and existing configuration. Source package files are empty; pipeline, test, Docker, configuration, report, reference, and workflow directories contain placeholders. Ruff configuration exists, but no dependency declaration or executable pipeline was found.
- No assignment guidelines or proposal were found in the repository or supplied with this task. Treat the user's requirements summary as supplied context awaiting verification; do not claim to have reviewed the source documents.
- Searched existing text for handoff references: none found. `docs/handoffs/` contains only `.gitkeep`; preserve it and use task worklogs for future handoffs.
- Attempted a baseline hash capture of non-Markdown files. It included the ignored local `.venv` and did not retain usable output, so it cannot establish a before/after hash comparison. Final verification instead compares the 29 visible non-Markdown project files with their initially inspected contents; see below.

### Documentation completed — 2026-11-29

- Populated all 18 requested documents: `README.md`, `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, `docs/PROJECT.md`, `docs/AI_PLAYBOOK.md`, `docs/ARCHITECTURE.md`, `docs/CONTRACTS.md`, `docs/DECISIONS.md`, `docs/STATUS.md`, `docs/RUNBOOK.md`, `docs/worklogs/README.md`, this worklog, `notebooks/README.md`, `data/README.md`, `artifacts/README.md`, `.github/pull_request_template.md`, and `.github/ISSUE_TEMPLATE/task.md`.
- Preserved and revised the existing README, including its Group 6 designation, scope, and source reference. Converted its UTF-16 encoding to UTF-8 for normal text review and corrected wording that implied working Docker/CI. Remaining requested documents had no substantive content to preserve.
- Centralized scope/ownership in Project, engineering standards in AI Playbook, logical flow in Architecture, agreements/TBDs in Contracts, accepted supplied direction in Decisions, observed maturity in Status, and pending operations in Runbook.
- Added concise assistant pointers, task/PR templates, worklog-as-handoff guidance, and directory conventions. Preserved `docs/handoffs/.gitkeep` and all other non-documentation scaffolding.

### Verification — 2026-11-29

- In-memory Python 3.12.10 documentation check: **PASS**, 18/18 required files nonempty and UTF-8 readable; 87 repository-relative links (including heading fragments) resolve; balanced code fences; no trailing whitespace; final newlines present. No dependency installation was needed.
- Issue-template metadata check: **PASS**, front-matter delimiters and five supported scalar fields (`name`, `about`, `title`, `labels`, `assignees`); quoted values parse as valid strings. This is a targeted structural check, not a GitHub-rendering test.
- `git diff --check`: **PASS**, no whitespace errors in tracked diffs. The Python check also covered untracked requested Markdown files.
- `git check-ignore -- data/check.parquet data/raw/check.parquet artifacts/model.bin mlruns/check .env`: **PASS**, all five representative paths are ignored; no sample files were created.
- Corrected the overbroad hash approach after unusable capture/JSON parsing. An in-memory Python comparison using `rg --files --hidden -g !.git` verified **29/29 visible non-Markdown project files** against initial inspection: `.gitignore` and `pyproject.toml` text unchanged, plus 27 still-empty scaffold files including `.env.example`, Python package files, and placeholders. The pre-existing ignored `.venv` was excluded and is unvalidated. No successful baseline hash comparison is claimed.
- Reviewed source claims, maturity wording, ownership, date/status labels, contract boundaries, and legacy handoff references against supplied context and initial repository inspection. The external TLC link was retained as a reference and was not browsed or verified.
- `git status --short`, `git branch --show-current`, and `git rev-parse HEAD` inspected; final branch/commit remain the starting values. No application tests, data jobs, notebook execution, service startups, or full-data verification were performed.

## Decisions, proposals, and assumptions

- Accepted direction comes from supplied project context; see [Decisions](../DECISIONS.md).
- Assumption: scaffolding is user-reported completed setup, supported locally only by file existence.
- Proposed schemas, time semantics, evaluation details, interfaces, and infrastructure choices remain open in [Contracts](../CONTRACTS.md); documentation does not approve them.
- The proposed 2019–2025 data period is unresolved. No dataset size or model performance is established.

## Blockers and unresolved questions

No blocker prevents documentation work. Original assignment/proposal verification, dataset coverage, originality, temporal semantics, feature availability, and serving design need team follow-up. See [Project](../PROJECT.md).

## Handoff and next steps

Documentation is complete for team review. Remaining product work is planned, not verified. No code, executable/service configuration, dependency installation, commits, or pushes were performed. Existing uncommitted work remains in place.

Recommended next three issues (titles are proposals; no issue numbers assigned):

1. **Verify assignment sources, review prior work, and agree initial data contracts.** Owner: everyone, with component owners approving their boundaries. Attach/reference the original guidelines and proposal, reconcile requirements, establish the distinct contribution, choose a small subset, and agree temporal/coverage, target, and feature-availability rules. Acceptance: source-backed requirements and accepted decision/contract updates, with remaining proposals explicit.
2. **Implement reproducible subset acquisition and Spark cleaning.** Owner: Tim; coordinate with both model owners. Depends on issue 1's input/quality contract. Acceptance: provenance/coverage manifest, unchanged raw inputs, explicit normalization/quality decisions, row/join reconciliation, repeatable writes, small checks and runbook evidence. Docker/environment and CI work can be scoped into follow-up tasks rather than assumed complete.
3. **Build demand/fare datasets and chronological baseline evaluations.** Owners: Kaushik (demand, MLflow setup) and Tramy (fare), each responsible for own experiment logging. Depends on accepted contracts and issue 2 outputs. Acceptance: leakage-safe features, training-only fitted preprocessing, agreed chronological splits/baselines/metrics, measured results and traceable artifacts; define the model handoff with serving consumers before integration.

Team agreement is still needed on exact dataset coverage/scale, originality, time/daylight-saving semantics, missing coverage, fare definition and prediction inputs, evaluation policy, storage/reruns, MLflow topology, serving mode, and API/model interfaces. No missing choice blocked this documentation task.

This worklog becomes shared with teammates only when committed and pushed through the team's normal review workflow; neither action is part of this task.
