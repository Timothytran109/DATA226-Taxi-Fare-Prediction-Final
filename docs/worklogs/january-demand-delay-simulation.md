# January demand delay simulation

## Identity and starting state

- Date: 2026-12-02. Codex assisting Tim with the batch simulation handoff to Kaushik. No issue or PR supplied.
- Branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. The checkout includes local ingestion, validation, hourly aggregation, and fare UI work. Preserve it.

## Plan and acceptance criteria

Verify the exact pinned hourly report, files and schema. Select and freeze ten zones using only Jan 1–21, then generate the three Jan 25–31 scenarios. Sample from count capacities with a fixed seed, cap both treatments to the same feasible budget per issue hour, and expose restored older history and unchanged weekly history. Keep targets accessible for evaluation and provide a scoring projection without targets or the withheld-count diagnostic.

Check deterministic sampling, coverage, restoration, and matched scenarios in fixtures. Publish the separate real-data batch in Docker, validate both Parquet outputs on readback, and verify immutable reuse. Record inputs, outputs, counts, checks, assumptions, and Kaushik's next scoring step.

## Milestones

- Located the pinned hourly report, all four Parquet parts, and Docker 29.9.3. The report hash matches the hourly handoff. Captured the existing fare UI code and documentation hashes for preservation checks.
- Implemented [delay_simulation.py](../../src/taxi_intelligence/features/delay_simulation.py) with the repository's Spark session, hourly inventory, and exclusive report publication helpers. The pilot samples ordinal ranges from counts in the bounded 195,672-row hourly grid. It verifies and publishes distinct evaluation and scoring Parquet directories.
- Published the real pilot. Recorded the training rank, per-issue budget and affected counts, and artifact inventory in the sibling report. Updated [D-012](../DECISIONS.md#d-012--january-batch-delay-pilot), the [contract](../CONTRACTS.md#january-batch-delay-simulation-v1), [runbook](../RUNBOOK.md#january-batch-delay-simulation), and [team handoff](../handoffs/demand-and-serving.md#tim--shared-inputs-experiment-and-replay).

## Verification evidence

Docker 29.9.3, Python 3.12.10, Spark 3.5.6 with `local[2]` and eight shuffle partitions, Java 17.0.15+6, 3 GiB container limit. The built pipeline image is `sha256:775079c2d1bada16dfb1dffe785697debe6a78a4bc55fe8ddcd5a99dcccd0ea1`.

- `docker compose config --quiet` and `docker compose build pipeline` passed. Ruff flagged a duplicate helper and a branch formatting issue before the build. Both were corrected.
- The first focused run, `docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -p test_delay_simulation.py -v`, returned five passes and one failure. The missing-input fixture expected different error text and its checksum setup also needed the sibling Parquet directory to reach the intended branch. Corrected the fixture setup and assertion. The full run, `docker compose run --rm -T -v "./tests:/app/tests:ro" pipeline python -m unittest discover -s /app/tests/unit -v`, passed **31 tests** in 62.765 s, including all six new tests. These cover training-window ranking and ties, deterministic sampling without replacement, shared capacity shortfalls, zero versus missing, next-hour restoration, corrupted readback refusal, missing/checksum-mismatched inputs, and an NTZ/scoring projection Parquet round trip under a non-UTC session.
- `docker compose run --rm -T pipeline python -m taxi_intelligence.features.delay_simulation` returned `published` after staged and published readback. It verified the exact hourly report checksum, identity, file inventory, Spark Parquet schema and source counts. Both published directories contain 132,552 rows. Each scenario had 44,184 keys across 263 zones and 168 issue hours, from Jan 25 00:00 through Jan 31 23:00 inclusive. The full readback checked one row per key, prior counts and coverage, unchanged target and weekly values, the per-issue treatment budgets, and 131,763 adjacent issue-hour restoration transitions.
- At each issue hour the control withheld zero and the two treatments withheld the same count. Each treatment requested 70,442 pickups and withheld 69,794, with a shortfall of 648 across eight issue hours. Spread affected 8,730 zone-hours across 220 zones, with 13–74 affected zones per issue hour. Concentrated affected 1,631 zone-hours across 10 zones, with 6–10 affected zones per issue hour. The frozen training rank was **132, 161, 237, 236, 230, 142, 186, 162, 138, 239**. The report records each zone's training total and all 168 issue-hour audit rows.
- `docker compose run --rm -T pipeline python /app/data/_verification/january-demand-delay-simulation/independent_readback.py` passed. The PyArrow diagnostic independently read the exact source and both output directories, recomputed ranking and capacities, checked key/lag/target/coverage relationships and affected counts, and verified the scoring projection and report audit against the written rows. The target total was 704,726 in each scenario. Parquet sizes were 434,989 bytes for the scenarios and 317,092 bytes for scoring.
- A fresh-container repeat of the primary command returned `reused`. The same command with `--verify-only` returned `verified`. Host snapshots matched for file paths, SHA-256 hashes, sizes, and modification times of the original hourly source across the run and both verifications, and for the publication across reuse and verify-only. The two existing fare UI files retained their original hashes.
- Spark reported larger serialized local tasks (2,929 KiB) in the real write. The bounded January run and both readbacks finished successfully. PySpark also emitted resource/deprecation warnings in fixtures. Runtime logs, snapshots, and the independent diagnostic are under ignored `data/_verification/january-demand-delay-simulation/`.
- Ruff lint and format checks, `git diff --check`, and `git check-ignore` for the report, Parquet output markers, and diagnostics passed. The documentation check resolved 109 relative links and anchors across six files.

### Artifact identities

- Input `data/demand/yellow/year=2024/month=01/v1/batch=9bc0ed5ba9b5a4ef22f127ad/hourly/`. Sibling report SHA-256 `b11e974a97eeb3860b97b88ba699d0b6d89a85f049e865f4a3edb76f46273f00`.
- Full output `data/demand/delay-simulation/yellow/year=2024/month=01/v1/batch=d68438c84a988999363ebfa0/scenarios/`. The sibling `scoring/` is the feature-input projection. The sibling `report.json` is 15,322 bytes with SHA-256 `1565c825997446b1a95a5f66adf65675666c7fd32e92f02c4ce53809ef62b5b6`. See the [contract](../CONTRACTS.md#january-batch-delay-simulation-v1) for the schema and field roles.

## Decisions and assumptions

- Use the requested pilot settings. Select seed 226, prior hour as the only perturbed interval, and source-clock timestamps without time-zone conversion. Freeze ordered training-zone totals in the output identity. The simulator assumes the rest of the covered historical counts are available on schedule.
- Draw from ordinal pickup slots in ascending zone order using deterministic, independently seeded samples for each issue and treatment. Separate evaluation-only targets and the reconstructable withheld-count diagnostic from scoring input. Use the simulation flag for fallback routing.

## Blockers and unresolved questions

No Docker, input, or scenario data blocker remains. Source arrival times are unavailable. Restoration is checked for adjacent issues within Jan 25–31. The final issue restores at Feb 1 00:00 by the same rule, outside the published evaluation grid. Frozen-model scoring depends on Kaushik's modeling work.

## Handoff and next step

Kaushik can run the same frozen model and preprocessing on all three scoring slices, then join evaluation-only labels and compare with the weekly fallback on identical eligible zone-hours. The [handoff](../handoffs/demand-and-serving.md#kaushik--demand-model-evaluation-and-serving) records the split, fallback routing, and eligibility rules. The publication and changes remain local. No commit or push was made.
