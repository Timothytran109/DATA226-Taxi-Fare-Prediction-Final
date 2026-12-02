# January–February 2024 route-and-time fare median handoff

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02. The rule is a completed offline experiment; deployment is pending.

Owner area: fare modeling (Tramy). Run on 2026-12-02 with Claude Code assisting. Status: **PASS** in Docker on the real data. The frozen route-and-time rule lowered test MAE from **USD 3.0572 to 2.9077** against the plain route median. Changes are local and uncommitted. The API and the served fare lookup were not changed.

This file also serves as the task worklog. It replaces the stopped [CatBoost experiment](fare-catboost.md), which produced no model or test score.

## Starting state

Branch `tim/data-profiling`, base `d6ea399`. The checkout holds uncommitted work from several agents and was preserved.

## Plan

1. Add a Spark module that reads both pinned accepted batches and applies the existing fare eligibility rules, checked row for row against the existing January function.
2. `select`: fit medians on training rows, choose the minimum bucket size on validation, and freeze the rule with its median tables. Rows from Feb 22 onward are filtered out before any aggregation.
3. `score`: apply the frozen tables to Feb 22–29 and report on the same eligible trips.
4. Verify with fixtures, a rerun, and an independent recomputation. Run in the existing pipeline image without rebuilding it.

## Rule definitions fixed before any scoring

| Item | Choice |
|---|---|
| Splits on recorded pickup time | train `[2024-01-01, 2024-02-15)`, validation `[2024-02-15, 2024-02-22)`, test `[2024-02-22, 2024-03-01)` |
| Plain route median | Median fare per pickup–drop-off pair, training only; unseen pair uses the overall training median |
| Time bucket | Pickup–drop-off pair, day type, time of day |
| Day type | Weekend is Saturday or Sunday; every other day is a weekday, holidays included |
| Time of day | overnight 00–05, morning 06–09, midday 10–15, evening 16–19, night 20–23 (pickup hour, inclusive) |
| Fallback | Bucket median if the bucket has at least the minimum training trips; otherwise the plain route median; unseen pair uses the overall training median |
| Minimum bucket size candidates | 1, 2, 5, 10, 20, 30, 50, 100, 200, 500, 1000 |
| Selection | Lowest validation MAE; a tie takes the larger minimum |
| Recommendation | Prefer the time-bucket rule only if its validation MAE is below the plain route median's |
| Median method | Spark `percentile_approx`, accuracy 1,000, as in the existing baseline |

Day types and time-of-day boundaries were not tuned. Recorded pickup time is a proxy for requested time. The target is `fare_amount` in USD.

## Files changed

- [fare_time_median.py](../../src/taxi_intelligence/models/fare_time_median.py) (new), SHA-256 `b91db975acb5445ca6ddb911f7d021bc502c44bb7b7daf3eca282863da6f030b`
- [test_fare_time_median.py](../../tests/unit/test_fare_time_median.py) (new, three fixtures)
- This handoff (new), and a stop notice in the [CatBoost handoff](fare-catboost.md)

## Rerun

PowerShell, from the repository root, with the pipeline image built and both accepted batches present. The image is not rebuilt; source is mounted read-only.

```powershell
$run = @('compose','run','--rm','-T','-v','./src:/app/task-src:ro','-e','PYTHONPATH=/app/task-src','-e','PYSPARK_SUBMIT_ARGS=--driver-memory 2g pyspark-shell','pipeline','python','-m','taxi_intelligence.models.fare_time_median')
docker @run select
docker @run score
docker @run select --verify-only
docker @run score --verify-only
```

Tests:

```powershell
docker compose run --rm -T -v ./src:/app/task-src:ro -v ./tests:/app/tests:ro -e PYTHONPATH=/app/task-src pipeline python -m unittest discover -s /app/tests/unit -p test_fare_time_median.py -v
```

A first run reports `published`; an unchanged rerun reports `reused` and recomputes the metrics from the saved median tables. The batch identity includes the code hash, so a code change needs a new `select` before `score`. Inspect a leftover `.lock` file or a batch without its report before retrying.

## Inputs

| Month | Accepted batch under `data/processed/yellow/year=2024/` | Report SHA-256 |
|---|---|---|
| January | `month=01/v1/batch=8e64286012e892812aeae741/accepted/` | `e5c77c16a8815472ffee52f0267fa25a57d68af733bef1fdb6a0db068d2c381d` |
| February | `month=02/v1/batch=524cf7ef7ead9693d266e5f4/accepted/` | `0852577d984348d57c06150c3172bea5d7cd94373a95607726489deda0040679` |

TLC zone lookup SHA-256 `1a99e105092230f8620f301edcca7f80d3080642ff404d28ed957d3fa222c8ed` (263 geographic zones).

## Eligibility

A trip is eligible with a geographic drop-off zone and a finite, strictly positive `fare_amount`. Repeated trip occurrences are kept.

| Split | Accepted | Non-geographic drop-off | Fare not finite and positive | Both | Excluded | Eligible |
|---|---:|---:|---:|---:|---:|---:|
| train | 4,370,866 | 27,596 | 56,585 | 542 | 83,639 | 4,287,227 |
| validation | 702,426 | 4,345 | 10,312 | 122 | 14,535 | 687,891 |
| test | 875,714 | 5,445 | 12,491 | 134 | 17,802 | 857,912 |

## Validation: choosing the minimum bucket size

687,891 trips. The plain route median scored **MAE USD 2.9887**. Unseen routes took the overall median (USD 12.80) on 1,544 trips (0.22%) under every setting.

| Minimum training trips | MAE (USD) | Bucket median used | Fallback to plain route median |
|---:|---:|---:|---:|
| 1 | 2.8883 | 98.88% | 0.90% |
| 2 | 2.8789 | 98.19% | 1.59% |
| **5** | **2.8721** | 96.80% | 2.97% |
| 10 | 2.8730 | 95.19% | 4.59% |
| 20 | 2.8788 | 92.46% | 7.31% |
| 30 | 2.8853 | 90.13% | 9.64% |
| 50 | 2.8962 | 85.77% | 14.01% |
| 100 | 2.9165 | 76.50% | 23.27% |
| 200 | 2.9372 | 62.15% | 37.62% |
| 500 | 2.9619 | 37.87% | 61.91% |
| 1000 | 2.9781 | 19.76% | 80.02% |

**Frozen: minimum 5.** Its margin over 10 is only USD 0.001, so the exact threshold in that range matters little. The rule was published at `2026-12-02T10:12:37Z`; scoring started at `10:12:58Z`.

## Results on the same eligible trips

| Split | Trips | Estimator | MAE (USD) | Bucket median | Fallback to plain route median | Fallback to overall median |
|---|---:|---|---:|---:|---:|---:|
| validation | 687,891 | Plain route median | 2.9887 | — | — | 1,544 (0.22%) |
| validation | 687,891 | Route-and-time, minimum 5 | 2.8721 | 665,912 (96.80%) | 20,435 (2.97%) | 1,544 (0.22%) |
| **test, Feb 22–29** | 857,912 | Plain route median | **3.0572** | — | — | 2,033 (0.24%) |
| **test, Feb 22–29** | 857,912 | Route-and-time, minimum 5 | **2.9077** | 831,292 (96.90%) | 24,587 (2.87%) | 2,033 (0.24%) |

Rule minus plain: **-0.1167** on validation and **-0.1495** on test.

Test trips by the level of the rule that served them:

| Served by | Trips | Plain route median MAE | Route-and-time MAE |
|---|---:|---:|---:|
| Bucket median | 831,292 | 2.9096 | 2.7553 |
| Plain route fallback | 24,587 | 5.6868 | 5.6868 |
| Overall median, unseen route | 2,033 | 31.5986 | 31.5986 |

On test, the rule had a smaller error on 317,700 trips, a larger one on 231,434 and the same on 308,778. These counts and the daily figures below came from the verification script.

**Post-hoc observation, not used to change the rule.** The rule beat the plain median on each of the eight test days (daily difference -0.06 to -0.22). On validation it was worse on one day only, Monday Feb 19 (+0.09), the Presidents' Day holiday, which the rule treats as an ordinary weekday.

## Recommendation

Prefer the route-and-time rule with minimum bucket size 5. The choice was made on validation, and the test week agrees. It is **not deployed**: the API still serves the January 1–21 route medians, which are a different fit from the plain median compared here.

## Artifacts

Git-ignored, under `artifacts/fare-time-median/2024-01_02/v1/`:

- `rule-batch=a273d95583429a41b4404896/`: `route-medians/` (28,749 routes), `bucket-medians/` (107,245 buckets), `overall/median.json` (USD 12.80) and `rule.json` with the full validation table. `rule.json` SHA-256 `b13294671892f867422838a2d38a94f80ef2e875856b60bff5861fe3a21189b5`.
- `test-batch=ce6e4b24ad3cd10309b158bb/metrics.json`: eligibility, validation and test results. SHA-256 `a07002e463ee2f21a76951dceea2e22be932b0406bde8b1fcf2fefcb4764fb74`.

## Checks run

- Three new fixtures passed in Docker: day-type and time-of-day boundaries on the NTZ clock under a Los Angeles session zone, sparse and unseen fallbacks with their rates, a repeated occurrence, the tie rule, and eligibility matching the existing January function.
- Both real steps confirmed that January eligible trips equal the existing function's output row for row, including multiplicities. Median tables cover each training trip once, and the median joins preserved row counts.
- `select` filtered pickups from Feb 22 onward before any eligibility count or aggregation. File checksums of the whole February batch were verified.
- Both steps reported `published`, then `reused`, then `verified` with `--verify-only`. Input batches, outputs and the served fare lookup (SHA-256 `d094f5424cef18428f621c6a0d98c7daf5a3d29b1dfbb5ee8c25f9c33fde936f`) kept identical sizes, modification times and checksums across the reruns.
- A separate pandas script read the accepted Parquet directly and reproduced eligibility and split counts, every route and bucket training count, all validation thresholds, the test MAEs, fallback counts and the by-level table to within 1e-9. Every saved route and bucket median lay within the stated rank tolerance. The script was temporary and is not in the repository.
- Ruff 0.17.6 check and format check passed on both new files; `git diff --check` passed. The full unit suite was not run.

## Limitations

- `percentile_approx` is not exactly repeatable across Spark parallelism. Against route medians from the earlier CatBoost preparation (same training trips, more cores), 4 of 28,749 routes differed by USD 0.06–0.13. Plain-median MAE moved by about 0.000001. The saved tables are the record; refitting may not reproduce them byte for byte.
- One eight-day test week, including Feb 29, after about six weeks of training. No uncertainty estimate.
- Holidays are not distinguished, and time boundaries are fixed by judgment.
- Unseen routes are rare but poorly served by the overall median (MAE about USD 31.6).
- The earlier CatBoost preparation had already counted test-week eligibility and attached plain-median predictions, without computing an error. Nothing from it was used to choose this rule.

## Next step

If the team adopts the rule, export its tables as a new versioned serving artifact and agree an API change: the current response states `requested_time_affects_estimate: false`. Confirm any final claim on a fresh period such as March, and decide then whether holidays need their own day type.
