# January–February 2024 CatBoost fare model handoff

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02. The CatBoost files described here were not published.

Owner area: fare modeling (Tramy). Run on 2026-12-02 with Claude Code assisting. Status: **stopped by user before completion; no model and no results**. Replaced by the [route-and-time median experiment](fare-time-median.md).

This file also serves as the task worklog.

## State at the stop

- `prepare` completed and published `data/fare-catboost/yellow/2024-01_02/v1/batch=3db82eb0a5157f52e098d209/`: 4,287,227 training, 687,891 validation and 857,912 test eligible trips, with route-median predictions attached. It computed counts for the test split, but no error metric.
- `train` was interrupted with SIGINT at 02:09 local time during the first of three candidates (depth 6, learning rate 0.1), about iteration 800 of at most 2,000. The container exited with code 130. The publish step removed its lock and empty staging directory.
- No model file, validation report, serving recommendation or test prediction exists. **The test step never ran.**
- Unfinished validation progress was diagnostic. No completed validation or held-out metric is reported.

Logs, the removed lock's content and the timing script are under `data/_verification/fare-catboost/` (Git-ignored).

## Files kept

The CatBoost prototype source, fixtures, dependency lock and isolated Docker setup remain in the local checkout. The handoff branch includes the completed replacement instead.

## Original plan, for reference

Splits on recorded pickup time were train `[2024-01-01, 2024-02-15)`, validation `[2024-02-15, 2024-02-22)` and test `[2024-02-22, 2024-03-01)`. Candidates were depth 6 and 8 at learning rate 0.1 and depth 8 at 0.3, MAE loss, early stopping after 50 rounds, selected on validation. Categorical features were pickup zone, drop-off zone and their pair; numeric features were pickup hour and weekday.
