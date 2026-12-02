# Teammate publication

## Starting state and plan

2026-12-02, Windows, branch `tim/data-profiling` at `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`, with an empty index and substantial existing work. Verify source artifacts and fare completion, reconcile the operator and research docs, review each selected path, run focused checks, and publish to the non-default branch after inspecting the staged tree. Preserve all generated and unfinished work.

## Evidence and decisions

- GitHub CLI confirmed `Timothytran109/DATA226-Taxi-Fare-Prediction-Final`, default branch `main`, and authenticated admin access. Fetch succeeded. No remote `tim/data-profiling` ref existed at review time, so there was no divergence on the destination feature branch.
- Reviewed both pages of the course guidelines. A separate DATA 226 Copilot audit file and teammate sheet were not found in the repo, local attachment inventory, Desktop, or Downloads. Used the supplied audit summary as context and rebuilt [Teammate Start Here](../START_HERE.md) from the verified checkout.
- The fare job was running at the first inspection and had finished before staging. The finished `fare_time_median.py` and held-out report hashes matched the dated handoff on repeated checks. The held-out metrics JSON confirmed minimum 5, 857,912 trips, and $3.0571936632195373 to $2.9076683506000616 MAE. Its source, three focused tests and handoff are included. CatBoost implementation files and generated data stayed local. The stop record documents that the test never ran.
- Reviewed the explicit staged path list, checked file types and hashes, parsed Python source and JSON, checked the notebook for execution errors and scanned for common credential formats. The 223-file bundle was written under ignored `data/_verification/teammate-publication/` and fully read back against its SHA-256 and size manifest. The archive remains local for team transfer.

## Checks actually run

- Existing combined API, demand API, fare API, demand UI, fare client and MLflow import fixtures passed (4, 6, 4, 3, 2 and 2 tests). Commands used `python -m unittest discover -s tests/unit -p test_<area>.py` with `PYTHONPATH=src` in the API or MLflow virtual environment.
- Docker unit fixtures passed for `test_fare_time_median.py` (3) and `test_january_midtown_replay.py` (2), with the documented read-only source and tests mounts. Pipeline, replay and notebook Compose configuration checks passed. The separately dated [Kafka replay](january-kafka-replay.md) records the real reset and replay checks. The earlier [rehearsal](local-demo-rehearsal.md) also has a retained terminal log with full parity; this publication did not reset a shared broker or rerun training.
- Live smoke on spare local ports used the combined API launcher at 18004 and Streamlit 1.68.0 at 18511/18512. Both fare requests and the demand request returned HTTP 200. Headless Chrome submitted both forms, observed fare $105.00 and $12.80, and verified the updated demand caption, weekly 606, actual 533 and the delay table. The temporary target install initially enabled Streamlit development mode, which rejected custom ports; explicitly setting development mode false resolved it. Only the test servers started for this check were stopped.
- The local MLflow import command reused four runs and verified each attached report by SHA-256. Training was outside that command.

## Takeover review and fresh-clone checks

Dated 2026-12-02. The notes above are the earlier agent's record. While that publication was still in progress, a second agent (Claude Code) was given the same task, and the owner assigned publication to Claude Code. It snapshotted the staged work, rechecked reported numbers against local source reports, scanned the staged tree for secrets, personal paths and generated files, ran Ruff check and format on the 47 published Python files, confirmed the notebook has no saved error outputs, and restaged explicit path lists as commits `2c9d756` and `748c051`.

### Fresh-clone defects fixed before publication

- The plain pipeline image cannot run the full suite because it has neither NumPy nor FastAPI. The [runbook](../RUNBOOK.md#run-the-tests) now installs both hash-locked sets in a disposable container.
- The dashboard install was unpinned. Added `requirements.ui.in` and the hash-locked, Windows-compiled `requirements.ui.lock`.
- The Compose image name followed the clone directory. `compose.yaml` now fixes the project name, which the replay and notebook Compose files depend on.
- A Windows checkout with `core.autocrlf=true` would change the bytes of source and contract files that artifact identities hash. `.gitattributes` now pins the line endings used by the verified reports.

### Checks run from fresh clones

Both clones were made from the local repository at `748c0516f6a49face66cd30148ba064220ff3c05` on Windows with `core.autocrlf=true`.

- Compose resolved the image as `data-226-final-project-pipeline`. The API, UI and MLflow environments installed from their hash locks and passed `pip check`.
- 21 host tests passed: combined API 4, demand API 6, fare API 4, demand UI 3, fare client 2, MLflow import 2.
- Under the separate Compose project `data226clone`, the image built, `taxi-smoke` passed and the full container suite ran **70 tests, OK**. The original checkout's image tag was unchanged.
- The bundle ZIP matched its published SHA-256, all **223 files** matched the manifest after extraction, and merging them into a clone left `git status` clean.
- With the bundle in place, the combined API on a spare port returned fare $105.00, fallback fare $12.80, and demand 606 weekly forecast, 533 actual, concentrated model prediction 497.4421129094179.
- Headless Chrome submitted both Streamlit forms using the documented commands on spare ports and the hash-locked UI environment. The earlier development-mode flag was not needed. The test servers were stopped.
- Raw-data reproduction in a clone without the bundle completed with exit code 0. Both TLC downloads matched the expected raw SHA-256 values. January validated 2,964,624 rows into 2,952,588 accepted and 12,036 quarantined; February validated 3,007,526 into 2,996,418 and 11,108. January hourly targets built from the new report had 195,672 zone-hours, 119,463 of them zero, summing to 2,952,588 pickups. The new batch IDs differ from the pinned ones, as the runbook describes. February hourly and later stages were not rebuilt from these new batches.

### Not verified from a fresh clone

- The pinned `--verify-only` or reuse stages on bundle inputs (hourly grids, delay scenarios, demand baseline, model scoring, February GBT, route-and-time fare).
- The four-run MLflow import, the isolated Kafka replay and the notebook Compose run. Their evidence comes from the original checkout.
- A clone fetched from GitHub, any non-Windows host, and CI (the repository has no GitHub Actions workflow).

Verified numbers and their scope are unchanged: the API serves the January plain route median, the route-and-time fare result is offline only, and the CatBoost prototype is stopped before test and left untracked.
