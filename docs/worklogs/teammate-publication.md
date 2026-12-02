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
