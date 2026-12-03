# Final results report and final-scope documentation

## Identity and starting state

- Task: `final-results-docs` (no issue number). Date: 2026-12-03. Owner: Kaushik, with Claude assisting.
- Purpose: (A) produce a verified results report for the 14-month full-span training run; (B) update the shared documents to the final scope confirmed by the team; (C) submit for review on a task branch.
- Branch `kaushik/final-results-docs`, created from `origin/main` at `8d4811c` (PR #8 merged). Clean working tree at start.
- Scope: documentation only. No model, data, API or dashboard code changes. Data, artifacts, model files and `report.json` stay Git-ignored and uncommitted.

## Plan and acceptance criteria

1. Read `artifacts/fullspan-2023/report.json` and report only facts from it or from commands actually run here; write "NOT AVAILABLE" where a fact cannot be established.
2. Verify leakage boundaries, the GBT result, the model-selection rule, MLflow runs, unit tests and artifact sizes with real commands. Do not change models.
3. Write `docs/FINAL_RESULTS.md` (13 sections). Update Decisions (new D-014), Status, Start Here, README, Project, Architecture, Runbook and Demo run-sheet to the final scope, linking to the results report instead of repeating figures where practical. Preserve superseded records.
4. Flag contradictions between documents and code rather than silently resolving them.
5. Checks: every figure cross-checked against `report.json`; relative links resolve; `git diff --check` clean; only documentation files changed.

## Milestones and changes

1. **Facts gathered (Part A).** Read `report.json` (SHA-256 `6bce3d51…`), then ran a read-only Spark verification script over the 14 cleaned months. It checked the training windows, lags, zone-hour profile, route medians, fare encoders and GBT internals. GBT error by zone volume came from the saved predictions; MLflow runs and logged artifacts came from Kaushik's `mlflow.db` (read-only SQLite); artifact sizes were measured on both copies. The check script is not committed; it changes nothing.
2. **`docs/FINAL_RESULTS.md` written** with the 13 requested sections, each figure traceable to `report.json` or a check below.
3. **Docs updated to the final scope (Part B):** Decisions (new D-014; status notes on D-003, D-005, D-006, D-007 and D-013, none deleted), Status (dated full-span section and final remaining work), Start Here (final index, headline, lineage; older material labelled history), README (headline, dataset, goals, system, retraining as future work), Project (scope, proposal table, ownership notes from Git history, milestone status column), Architecture (verified final-flow diagram; earlier flows labelled), Runbook (new "Full-span models (final)" section; bundle marked pending; retraining and replay marked future work) and the Demo run-sheet (rewritten for the full-span dashboard, 7 minutes).
4. Only documentation changed: 10 files (2 added, 8 modified). No code, data, artifacts or `report.json` are staged.

## Verification evidence

All checks ran on 2026-12-03 against `main` at `8d4811c` and the artifacts in `artifacts/fullspan-2023/`.

| Check | Outcome |
|---|---|
| Artifact copies identical | Cloud workspace and Kaushik's machine: 93 files, 6,212,215 bytes, same `report.json` SHA-256 |
| Spark recount vs `report.json` | Per-month accepted/quarantined counts match for all 14 months; fare rows 37,292,788 / 2,895,346 / 2,937,684; demand rows 2,259,696 / 195,672 / 183,048 |
| Training windows | Fare train pickups 2023-01-01 00:00:00 to 2023-12-31 23:59:59; demand train hours 2023-01-08 00:00 to 2023-12-31 23:00 |
| Lags | 0 mismatches against pickups k hours earlier (k = 1, 24, 168) over 2,682,600 grid rows |
| Zone-hour profile | Train-only profile reproduces 378,720 saved predictions within 2.27 × 10⁻¹³; all-hours profile differs by up to 0.598 |
| Route medians / encoders | 44,282 of 44,282 saved medians equal a 2023 recompute (33,234 equal a 14-month recompute); `StringIndexer` order equals the 2023 frequency order only |
| GBT | Assembler order equals `DEMAND_FEATURES`; `maxBins` 32; highest `lag_1h` split 166.5 versus training 99th percentile 262 |
| Size measures | Parquet footers: 735,930,100 compressed and 1,192,909,039 uncompressed column-chunk bytes; Jan+Feb footer sum 158,338,390 reproduces the earlier docs |
| MLflow | Experiment `DATA 226 full-span training (2023 -> 2024)`: 2 FINISHED runs (49 and 61 params, 8 and 16 metrics); artifacts include `report.json` and the model folders |
| Unit tests | `python -m unittest discover -s tests/unit` (Python 3.12.3 built from the repo locks, Java 17): attempt 1, 81 run and 23 errors (`PYTHON_VERSION_MISMATCH`, environment); attempt 2, 84 run and 7 errors (5 `/app` paths, 2 timezone); attempt 3 with `TZ=UTC` and `/app/configs`: **Ran 84 tests, OK**. A timezone-only rerun of the four affected modules confirmed exactly 2 timezone-dependent tests |
| Demo values via API (`TestClient`) | Midtown Feb 14 18:00: 561 actual, 570.58 linear, live difference 0.0; JFK 08:00: 93 / 100.41; Midtown Feb 11 18:00: 192 / 268.88; what-if 800 → 652.9; JFK→Midtown fare $70.00 |
| Numbers in changed docs | Every number on an added line was compared with `report.json` and the check outputs; the 31 unmatched tokens were reviewed by hand (code line numbers, ports, HTTP codes, percentile labels, years, counts verified above) |
| Links | 351 relative links and anchors in the 10 changed files resolve; one link broken by a heading rename was fixed |
| `git diff --check` | Clean |

Not run: the documented Docker test command and Docker training (no pipeline image built here); a retrain; a re-fit of model coefficients.

## Decisions and assumptions

- D-014 records the final scope stated as team-confirmed in Kaushik's task request; this log does not create other policy.
- Assumption: GB means 10⁹ bytes. "6.37 GB" is reported as the decoded in-memory size, with the footer measures alongside.
- The served models' choice was made with test results visible; validation alone gives the same choice ([Final results §5](../FINAL_RESULTS.md#5-model-selection-check)).

### Contradictions flagged, not silently resolved

1. `AGENTS.md` still calls the D-005 replay "committed scope". It was not in this task's update list; it contradicts D-014 and needs a follow-up edit.
2. `CONTRACTS.md` still presents the retraining lifecycle as accepted behaviour. D-014 now treats it as future-work design; the contract text was not edited.
3. The Runbook's earlier clone step switches to `tim/data-profiling`, which is already merged into `main` (PR #3). A note was added; the command was left unchanged.
4. Start Here said verified work was "not on `main`". That was stale after PR #3 and has been updated, with the history noted.
5. The earlier run-sheet cited "19 unit tests"; the suite on `main` runs 84. Its routes (`/demand/forecast`, `/fare/estimate`) belong to the January app, not the full-span app.
6. The task request lists three dashboard tabs; the code has four (Live prediction, PR #8). The docs follow the code.
7. Dataset size labels: "6.4 GB" (decoded in memory), "6.6 GB" (PR #5 title, not reproduced) and the earlier docs' footer measure are different quantities.
8. Two fare tests depend on the process timezone (`fare_baseline.py` datetime literals), and five tests assume the Docker `/app` layout.

## Blockers and unresolved questions

- **Push and PR from this workspace were denied** (permission to attach the repository with push access was refused, and the local GitHub token is invalid). The branch, commit, push and PR are therefore left to Kaushik, using the commands and PR text provided in the task reply. No repair attempt was made beyond requesting access once.
- Docker reproduction of the 14-month run remains unverified (owner to be agreed).

## Handoff and next steps

Complete for review once pushed. Next: open the PR from `kaushik/final-results-docs` and get Tim's review; follow-up edits to `AGENTS.md` and `CONTRACTS.md` for D-014; run the 14-month job once in Docker with a raised memory limit; publish a checksummed full-span bundle; fix the timezone-dependent literals in `fare_baseline.py`.
