# January–February demand GBT correction

For current commands, serving defaults and verified status, see [Teammate Start Here](../START_HERE.md) and the [Runbook](../RUNBOOK.md#teammate-demo-and-reproduction). The dated notes below record the original work; follow-up: published on `tim/data-profiling` on 2026-12-02. This candidate is offline and is not served.

## Starting state and plan

2026-12-02, branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. Kaushik owns demand modeling. Tim supplies the accepted and hourly data. Use a disposable runner based on the existing pipeline image and the pinned NumPy wheel. Preserve the January artifacts, serving code, and concurrent work.

1. Verify the pinned January hourly and February accepted batches. Publish a separate February hourly grid with the same geographic and NTZ rules, then verify exact lag joins across midnight and the first seven days of February.
2. Fit a GBT on the residual above the weekly baseline. Use Jan 1–Feb 14 for training and history, Jan 1–7 for lag warm-up and the frozen zone activity lookup, and Feb 15–21 to choose between two bounded tree depths at fixed other settings. Save only the validation winner and reload it before scoring Feb 22–29.
3. Score complete, spread and concentrated history with the same frozen pipeline. Select the ten busiest geographic zones from covered Jan 1–Feb 14 pickups. Use the January seed and matched per-hour withholding budget. Compare all policies on one paired denominator and report weekly-zero and affected subsets.
4. Verify the published Parquet, model and metrics JSON, and record exact commands and outcomes here.

Inputs and evaluation design follow the [weekly baseline](demand-baseline.md), [January model](demand-model.md), [delay simulation](../worklogs/january-demand-delay-simulation.md), and [February ingestion](../worklogs/february-ingestion-validation-pilot.md) handoffs.

## Features and protocol

| Item | Rule |
|---|---|
| Training/history | `[2024-01-01, 2024-02-15)`. Jan 1–7 supplies the first weekly lag and the zone activity lookup. |
| Validation | `[2024-02-15, 2024-02-22)`. Select depth by paired MAE, then shallower depth for an exact tie. |
| Final test | `[2024-02-22, 2024-03-01)`. Reload the frozen winner before scoring. |
| Features | Previous-hour, two-hours-ago and same-zone weekly pickup counts, numeric NTZ hour and weekday, and the zone's `log1p` mean covered hourly pickups from Jan 1–7. |
| Model | Spark MLlib GBT, residual label `actual_pickup_count − weekly_lag`. Compare depths 4 and 6 on validation, each with 24 iterations, step size 0.1, 32 bins, minimum 30 instances per node, seed 226 and default squared loss. |
| Prediction | `max(0, weekly_lag + predicted_residual)`, in pickups per zone-hour. |
| Eligibility | Require a covered, non-null target and all three covered, non-null history counts for a paired score. Covered zeros are valid. Warm-up keys and unavailable history are excluded, with one reason per held-out key. |
| Delay and fallback | Select ten zones by covered training-period pickups with ties by ascending zone ID. Use distinct ordinal sampling without replacement (seed 226), the floor of 10% of the previous hour's covered pickups, capped to capacity in both treatments. Restore the prior-hour withholding one issue hour later. Use the weekly prediction on each treatment's flagged keys for the fallback policy. The affected subset is the eligible union of both treatment flags. |

The forecast-time model receives the target clock and lag inputs, and uses zone ID only to look up the frozen activity feature. The assembler excludes targets, simulation flags, counts withheld, and scenario names. Covered pickup history is assumed to be available by the forecast issue time, subject to the simulated withholding. The source has no arrival timestamps. Clock values remain `timestamp_ntz`.

## Commands

PowerShell from the repository root. The disposable container mounts the checkout source read-only and installs the existing hash-pinned NumPy wheel. No shared image rebuild or dependency edit is needed.

```powershell
$run = @('compose','run','--rm','-T','-v','./src:/app/task-src:ro','-v','./requirements.demand-model.lock:/app/requirements.demand-model.lock:ro','-e','PYTHONPATH=/app/task-src','pipeline','sh','-ec')
$setup = 'python -m pip install -q --user --require-hashes -r /app/requirements.demand-model.lock'
docker @run "$setup && python -m taxi_intelligence.features.demand.february_hourly"
docker @run "$setup && python -m taxi_intelligence.models.demand.gbt --february-report /app/data/demand/yellow/year=2024/month=02/v1/batch=667ad60f501f489dbae5a6c4/report.json"
```

Use the specific report path printed by the hourly command if the code or runtime changes. Identical inputs and implementation reuse the same identity-scoped outputs and verify readback.

## Hourly verification

| Input or output | Exact local artifact |
|---|---|
| January hourly input | `data/demand/yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/hourly/` |
| February accepted input | `data/processed/yellow/year=2024/month=02/v1/batch=524cf7ef7ead9693d266e5f4/accepted/` |
| February hourly output | `data/demand/yellow/year=2024/month=02/v1/batch=667ad60f501f489dbae5a6c4/hourly/` |

The February job returned `published` after staged and published Spark readback. It verified the accepted schema and provenance, shared zone lookup, identical hourly aggregation at readback, 183,048 unique keys across 263 zones and 696 hours, 109,878 covered zeros, 73,170 positive counts, and zero missing hours. The sum matched the pinned accepted count of 2,996,418. The coverage rule applies to the verified monthly input and observed records.

The February hourly report SHA-256 is `44870c6936cbf9d09dbac50d6a4b32198aed73beca97f2308547ebccab00500e`. Spark checked both directions of the comparison between exact January source keys and joined February keys, counts, and coverage. Matches crossing midnight were 263 for the one-hour lag, 526 for the two-hour lag, and 44,184 for the 168-hour lag. All joins used the same zone and source-clock timestamp.

## Fitting and validation

| Cohort | Keys | Used | Excluded |
|---|---:|---:|---:|
| Jan 1–Feb 14 training/history | 284,040 | 239,856 | 44,184 warm-up keys |
| Feb 15–21 validation | 44,184 | 44,184 | 0 |

| Validation policy | MAE, pickups per zone-hour |
|---|---:|
| Weekly baseline | 4.198013 |
| GBT depth 4 | 3.786039 |
| GBT depth 6 | 3.700438 |

The validation winner was depth 6. Its frozen Spark pipeline is `artifacts/demand-gbt/yellow/year=2024/month=02/v1/batch=806584f17e1cd8a46860733e/pipeline/`. The sibling model report SHA-256 is `1c26c5c452eb79763cd549bd99b9944b8fda1e6c1125ce66d654dc85af641778`. Staged and published reloads reproduced the winner's validation metric. The held-out job loaded that exact published pipeline.

## Held-out results

All 50,496 Feb 22–29 zone-hours were scored, with zero exclusions. Every overall policy uses those same keys. The affected subset uses the same 10,700 keys for every policy, including the weekly baseline. MAE is in pickups per zone-hour.

| Policy | Overall | Affected |
|---|---:|---:|
| Weekly baseline | 3.893477 | 15.950935 |
| GBT with complete history | **3.434016** | **13.993761** |
| GBT with spread delays | 3.454649 | 14.091132 |
| GBT with concentrated delays | 3.484929 | 14.234032 |
| Spread with flagged-key weekly fallback | 3.842448 | 15.921256 |
| Concentrated with flagged-key weekly fallback | 3.523257 | 14.414911 |

Weekly fallback increased MAE for both treatments, overall and on the affected subset. Compared with using the delayed GBT throughout, fallback increased overall MAE by 0.387800 for spread and 0.038328 for concentrated. Both delays increased the GBT's error relative to complete history.

| Weekly lag | Paired keys | Weekly MAE | Complete GBT MAE | Spread GBT MAE | Concentrated GBT MAE |
|---|---:|---:|---:|---:|---:|
| Zero | 30,037 | **0.257582** | 0.318421 | 0.318270 | 0.318322 |
| Positive | 20,459 | 9.231536 | **8.008195** | 8.059341 | 8.134002 |

The measured overall improvement came from positive-weekly-lag keys. Predicting zero from a covered zero weekly lag gave lower MAE than the GBT in that cohort.

The concentrated zones in training rank order were 161, 237, 236, 132, 162, 230, 186, 142, 239 and 138. The control withheld zero. Each treatment withheld 86,256 pickups across 192 issue hours with exactly matched hourly budgets. Each requested 87,148 pickups, with a shortfall of 892 across seven hours. Spread affected 10,544 zone-hours across 222 zones and concentrated affected 1,867 zone-hours across all ten selected zones. Their flagged keys overlapped at 1,711 zone-hours.

## Output and verification

Scores and delay rows are in `data/demand/gbt-scores/yellow/year=2024/month=02/v1/batch=7622d7c0340d6347816e6d49/`. The `comparison/` Parquet has all six policies on one row per zone-hour, evaluation labels, flags and exclusion reasons. The `scenarios/` Parquet has 151,488 rows with the original labels, simulated history and withheld counts. The sibling `report.json` contains full-precision MAE, eligibility, zero/positive lag cohorts, the training zone rank, per-issue budget audit, and file inventory. Its SHA-256 is `60e6cc1ba0d5a169e56e6837bfd4ce11f56064ed01625eca2ea8f0a260868dcc`.

Spark verified that the complete scenario matches exact lag joins and that both stored output directories pass staged and published readback. It checked identical labels and matched keys across scenarios, nonnegative observed counts, allowance for one-hour restoration, and 150,699 adjacent issue-hour transitions. The original January hourly, delay, model and score reports still match their published SHA-256 values.

A separate local PyArrow diagnostic independently regenerated the held-out key set, training zone rank, withdrawal capacities and weekly/older lag counts from the two published hourly inputs. It checked all 151,488 scenario rows and recomputed all six MAEs on the overall, affected, zero-weekly-lag and positive-weekly-lag cohorts. The diagnostic and terminal logs are under ignored `data/_verification/demand-gbt/`. Exact invocation:

```powershell
docker compose run --rm -T pipeline python /app/data/_verification/demand-gbt/audit.py /app/data/demand/gbt-scores/yellow/year=2024/month=02/v1/batch=7622d7c0340d6347816e6d49
```

Targeted Ruff lint and format checks and `git diff --check` passed. The runner used Spark 3.5.6 on the existing pipeline image `sha256:066027383bc230b4934c32cd0d3b1c388ff8aee69e96ce7de6b33fce07062819`.

## Limitations and handoff

Results apply to the eight-day held-out period and the specified simulated delays. Actual arrival times and operational data latency remain unknown. The experiment evaluates one frozen pipeline and two validation candidate depths on these dates. Test errors cannot establish performance on future months. Existing January model and serving behavior remain in place. Generated output and verification logs are Git-ignored. No commit or push was made.
