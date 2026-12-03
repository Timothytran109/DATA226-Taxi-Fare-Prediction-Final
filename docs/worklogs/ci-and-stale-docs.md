# CI workflow, timezone-safe tests and stale-scope docs

## Identity and starting state

- Task: `ci-and-stale-docs` (no issue number). Date: 2026-12-03. Owner: Tim, with Claude assisting.
- Purpose: follow-ups from the final-scope review: (1) add a lightweight CI check, (2) fix the two tests that only pass when the process timezone is UTC, (3) update `AGENTS.md`, `CONTRACTS.md` and the playbook that still described replay and retraining as committed scope.
- Branch `claude/confident-meitner-3a8s6x`, fast-forwarded to `origin/main` at `32808d8` (PR #9) before any edit. Clean working tree at start.
- Scope: one small shared helper, three call-site changes, one workflow file and documentation. No model, data, artifact, API or dashboard behavior changed.

## Plan and acceptance criteria

1. Reproduce the two timezone failures first, then fix them at the source and show they pass under a non-UTC timezone.
2. Add `.github/workflows/tests.yml` that installs the repo's hash-locked dependencies on Python 3.12 and Java 17 and runs `python -m unittest discover -s tests/unit`, with the repository linked at `/app` as in the Docker image.
3. Update the stale scope statements to point at D-014; keep the original text as history where it records an earlier decision.
4. Run the full suite in a clean environment built only from the lock files.

## Milestones and changes

- **Timezone bug.** `F.lit(<naive datetime>).cast("timestamp_ntz")` converts the datetime with the process timezone, so month boundaries shift on non-UTC machines. New `src/taxi_intelligence/common/timestamps.py` provides `ntz_literal()` (the same string-literal approach `fullspan_train.py` already uses). Used in `fare_baseline.py` (`split_condition`, January window) and `fare_model.py` (January window).
- **Left unchanged on purpose:** `zone_hourly.py` has the same pattern but its tests pass under a non-UTC timezone, and it records its own source hash in new publications, so changing it was not needed for this task. `fare_baseline.py` and `fare_model.py` are pinned to CRLF line endings in `.gitattributes` because verified reports hashed them; `fare_model.py` records its own file hash (`model_code_sha256`) in new runs. Nothing compares those hashes with a pinned value, so only newly produced January fare reports show the new hash.
- **CI.** `.github/workflows/tests.yml` runs on pushes to `main` and on pull requests.
- **Docs.** `AGENTS.md` (replay and retraining are future work), `CONTRACTS.md` (scope banner on the agreement register, status lines on the replay and retraining sections), `README.md` and `STATUS.md` (CI wording), `FINAL_RESULTS.md` §13 item 5 (dated update), and `AI_PLAYBOOK.md` (retraining references marked as future-work design).

## Verification evidence

Environment: Python 3.12 virtual environments built with `--require-hashes` from `build-requirements.lock`, `requirements.lock`, `requirements.demand-model.lock` and `requirements.api.lock`; Java 17 (system); `/app` linked to the repository checkout.

| Check | Outcome |
|---|---|
| Before the fix: `test_fare_baseline`, `test_fare_model`, `test_zone_hourly` with `TZ=America/Los_Angeles` | 2 errors: `ValueError: Accepted January input contains pickups outside January` |
| After the fix: same three modules, same timezone | Ran 5 tests, OK |
| Full unit suite after the fix, `TZ=America/Los_Angeles`, first environment | Ran 84 tests, OK (82 s) |
| Full unit suite, clean environment built with the exact install commands from the workflow (`build-requirements.lock` first), `TZ=America/Los_Angeles` | Ran 84 tests, OK (82 s) |
| Workflow file | Parses as valid YAML (6 steps). **Not run on GitHub**: the first Actions run is unchecked. |

Not tested: the workflow on GitHub-hosted runners (actions versions `checkout@v4`, `setup-python@v5`, `setup-java@v4` are used by name and were not exercised here); the Docker test command; any retraining or model re-fit.

## Decisions and assumptions

- No new project decision. The doc edits apply [D-014](../DECISIONS.md#d-014--final-scope-full-span-batch-models).
- Assumption: `ubuntu-latest` provides `sudo` for the `/app` symlink, as GitHub-hosted runners do.

## Blockers and unresolved questions

- Confirm the first CI run passes after this branch is pushed or merged. If it fails, record the log here.
- The hard-coded `/app` paths in code and tests remain; the workflow works around them rather than removing them.

## Handoff and next steps

Complete for review. Next: check the first GitHub Actions run; optionally fix `zone_hourly.py` the same way once its recorded code hash no longer matters; remove `/app` assumptions if the project outlives the demo.
