# January Midtown Center Kafka replay

## Identity and starting state

- Date: 2026-12-02. Codex assisting Tim with the batch-to-stream replay pilot and Kaushik's frozen scoring handoff.
- Branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. Demand, fare, dashboard, API and batch changes were already present. Keep them intact.
- Scope: zone 161, Midtown Center, at the NTZ target and issue hour `2024-01-25T19:00:00`. One forecast with simulated concentrated delay and a following restoration check.

## Plan and acceptance criteria

1. Verify the exact scenario/scoring, frozen pipeline and comparison identities from the [model handoff](../handoffs/demand-model.md). Derive aggregate history deltas from the input rows. Read evaluation labels and saved comparison values only after scoring and restoration.
2. Start one isolated local Kafka broker and demo topic. Send three historical count deltas and an explicit 19:00 cutoff record. Use Spark Structured Streaming with a replay-specific checkpoint to drain to a bounded Parquet event log. Assemble only deltas whose source hour has closed and whose simulated availability is at or before the cutoff.
3. Load the frozen Spark pipeline and score the assembled history. Write one immutable forecast row, with the weekly fallback separately. Send a delayed delta and 20:00 clock record, resume the same checkpoint, and verify restoration and forecast bytes. Read independent saved artifacts for full-precision prediction and count parity.
4. Run focused cutoff and reset checks and two clean Docker replays. Compare the results, event offsets, and single forecast row. Record exact commands, output paths, blockers, and the one-case versus aggregate MAE interpretation here.

## Investigation

- Found all three pinned report files with SHA-256 values matching the [team handoff](../handoffs/demand-and-serving.md) and [model handoff](../handoffs/demand-model.md). Docker 29.9.3 and Compose 5.7.0 are available. The repository has no previous Kafka Compose service. A pinned Confluent broker image is cached locally, and the existing pipeline image supplies Spark 3.5.6.
- The saved 44,184-key test comparison identifies the same Midtown Center hour. The full-precision comparison Parquet will be used as verification evidence. Forecast construction will use the Kafka event log and frozen model only.

## Milestones

- Added [isolated Compose](../../compose.replay.yaml), the [Maven Central resolver](../../docker/replay-ivy.xml), and the [replay runner](../../src/taxi_intelligence/replay/january_midtown.py). The runner mounts the existing source data and frozen artifacts read-only. The broker has a dedicated Compose project and no published host port. The existing pipeline image is reused without rebuilding it or changing the batch Compose file.
- Verified that Docker could reach Maven Central, the single-node Kafka broker became healthy, and the demo topic was created with one partition. Ivy resolved the Spark 3.5.6 Kafka connector and its dependencies from the Apache Maven Central repository. The disposable runner installed the existing hash-pinned NumPy 2.5.5 wheel for pipeline loading. [Spark Kafka integration guide](https://spark.apache.org/docs/3.5.6/structured-streaming-kafka-integration.html)
- The runner publishes two phases to Kafka, drains the connector with Structured Streaming `availableNow`, and aggregates the checkpointed event log with Spark. The 19:00 forecast is exclusively published before the runner sends the two 20:00 events. At the end, the runner checks saved comparison and prediction Parquet, the post-restoration feature count, and the immutable forecast.
- Two focused Spark/filesystem fixtures passed. They test a withheld event already present in the log at 19:00, exclusion of an unfinished target hour, cutoff and next-hour aggregation under a non-UTC Spark session, exclusive forecast publication, reset scoping, and symlink refusal.

## Decisions and assumptions

Use the [committed replay direction](../DECISIONS.md#d-005--committed-historical-replay-and-streaming) for a bounded aggregate replay. Advance the simulated NTZ clock in two explicit Kafka phases. These events represent aggregated pickups with synthetic availability, under the availability assumptions in the [delay simulation worklog](january-demand-delay-simulation.md). Use one partition and verify exact event IDs and offsets. Reserve a dedicated topic, replay ID, checkpoints and output path. Broader replay semantics remain in the [streaming contracts](../CONTRACTS.md#historical-replay-and-streaming-contracts).

## Commands

From the repository root in PowerShell, with Docker running. The existing `data-226-final-project-pipeline:latest` image is the runner base. Use the established `docker compose build pipeline` command if it is missing. Allow access to Maven Central and the Python package index for the disposable runner. The tested base image ID was `sha256:066027383bc230b4934c32cd0d3b1c388ff8aee69e96ce7de6b33fce07062819`. The isolated broker uses Confluent Kafka 7.8.0, pinned by digest in Compose.

```powershell
docker compose -f compose.replay.yaml config --quiet
docker compose -f compose.replay.yaml up -d --wait --wait-timeout 85 kafka
docker compose -f compose.replay.yaml exec -T kafka kafka-topics --bootstrap-server kafka:29092 --create --if-not-exists --topic data226-january-midtown-161-v1 --partitions 1 --replication-factor 1
docker compose -f compose.replay.yaml run --rm -T replay
docker compose -f compose.replay.yaml exec -T kafka kafka-get-offsets --bootstrap-server kafka:29092 --topic data226-january-midtown-161-v1 --time -1
```

Stop on nonzero exit. The job is bounded to two phases, each with a 60-second streaming wait. The forecast and report are retained after the job exits. For a clean replay, save the current output first if needed, then run the following commands and repeat the start and run commands above. The reset takes down only the isolated Compose project and clears only the named host replay directory. Run reset outside an active replay.

```powershell
docker compose -f compose.replay.yaml down --timeout 15 --volumes
docker compose -f compose.replay.yaml run --rm --no-deps -T replay python -m taxi_intelligence.replay.january_midtown reset
```

The focused fixture command used the existing pipeline service with read-only fixture and source mounts:

```powershell
docker compose run --rm -T -v "./src:/app/task-src:ro" -v "./tests:/app/tests:ro" -e PYTHONPATH=/app/task-src pipeline python -m unittest discover -s /app/tests/unit -p test_january_midtown_replay.py -v
```

## Artifact identities and event layout

| Role | Exact local path | Sibling report SHA-256 |
|---|---|---|
| Event source | `data/demand/delay-simulation/yellow/year=2024/month=01/v1/batch=d68438c84a988999363ebfa0/` (`scoring/` and `scenarios/`) | `1565c825997446b1a95a5f66adf65675666c7fd32e92f02c4ce53809ef62b5b6` |
| Frozen model | `artifacts/demand-model/yellow/year=2024/month=01/v1/batch=faf2bdb5258f3dfa4a37418d/pipeline/` | `539b132106604af4f4f9a9839113c254ed5fe7c7d57d1537a2790b160bb151b2` |
| Parity reference | `data/demand/model-scores/yellow/year=2024/month=01/v1/batch=12e73454fb110b990a465052/` (`comparison/` and `predictions/`) | `4be1dc23289c64e65f8b14bde1181080d64f1014e34bb81bb202846a3f24fcbd` |

Kafka topic `data226-january-midtown-161-v1`, partition 0, replay ID `jan-2024-midtown-161-1900-v1`. Record keys are unique event IDs within the replay. The JSON envelope carries version, event/replay ID, type, zone, scenario, simulated-delay label, and NTZ `available_at`. Count deltas also carry the source NTZ `pickup_hour` and integer `pickup_count_delta`. Clock-only events carry null pickup fields. Spark retains the JSON payload and Kafka partition and offset in the event log. It explicitly parses the two clock fields as `timestamp_ntz` for aggregation.

| Offset | Event | Source pickup hour | Available at | Delta |
|---:|---|---|---|---:|
| 0 | Weekly history | Jan 18 19:00 | Jan 18 20:00 | 606 |
| 1 | Restored older history | Jan 25 17:00 | Jan 25 19:00 | 580 |
| 2 | Observed previous hour | Jan 25 18:00 | Jan 25 19:00 | 455 |
| 3 | Forecast cutoff |  | Jan 25 19:00 |  |
| 4 | Withheld previous-hour arrivals | Jan 25 18:00 | Jan 25 20:00 | 179 |
| 5 | Restoration cutoff |  | Jan 25 20:00 |  |

The model receives only the target hour and its three count/coverage pairs, with the covered counts derived from the Kafka event log. The historical actual and full-precision saved comparison are opened after scoring. The forecast records the raw frozen-model result and weekly fallback as separate values.

## Verification evidence

Docker 29.9.3, Compose 5.7.0, Spark 3.5.6, Python 3.12.10, Java 17.0.15+6, NumPy 2.5.5. The first real run consumed four initial records and two restoration records on the same Structured Streaming checkpoint. The broker end offset reported by `kafka-get-offsets` was `data226-january-midtown-161-v1:0:6`. The two focused Docker fixtures passed in 10.968 seconds.

- Saved the first report and forecast, brought down the isolated Compose project, and ran the scoped reset. Confirmed the replay directory was absent and the recreated topic's end offset was `data226-january-midtown-161-v1:0:0`. The second live run again consumed offsets 0–5 and wrote one forecast row. The broker independently confirmed end offset 6.
- Both runs produced byte-identical `forecast.json` (SHA-256 `39bdcb45f4119d2926ce6c73a3c8268a530988f5fbdcce6c5d83664e0f8ed505`) and `report.json` (SHA-256 `38e9b7141187bf20bb18f37a41bddec59c71f85d6f2d19a49e7132319d1f8f8d`). The runtime also verified each forecast's hash and modification time before and after the late arrival. Reported counts and restored history matched the pinned scenario and saved full-precision rows.
- Compose config validation, targeted Ruff lint and format checks, `git diff --check`, and Git ignore checks passed. A local check resolved 59 Markdown links and anchors. Spark emitted Hadoop native-library and streaming adaptive-execution warnings. Both real runs exited successfully.

| Real replay check | Observed result |
|---|---:|
| Observed previous-hour pickups at 19:00 | 455 |
| Restored two-hours-ago pickups at 19:00 | 580 |
| Weekly lag at 19:00 | 606 |
| Frozen model prediction at 19:00 | 497.4421129094179 |
| Absolute difference from saved concentrated prediction | 0.0 |
| Weekly fallback prediction | 606 |
| Historical actual, evaluation only | 533 |
| Newly available at 20:00 | 179 |
| Restored 18:00 count at 20:00 | 634 |
| Forecast rows and issued-file mutation | 1 row, identical hash and modification time during restoration |

The concentrated prediction happened to be closer for this example (absolute error about 35.56, versus 99.96 for the complete-history model prediction of 632.9620310990128). Across all 44,184 held-out zone-hours, concentrated delay increased model MAE from **3.4851** to **3.8350** pickups per zone-hour. These aggregate errors come from the frozen batch comparison.

Output root `data/replay/midtown-center/jan-2024-midtown-161-1900-v1/` contains one `forecast.json`, a `report.json` with parity and restoration results, `events/` Parquet, and `checkpoint/`. Terminal logs and the first-run report and forecast copies are under ignored `data/_verification/january-kafka-replay/`.

## Blockers and handoff

Kafka, connector resolution, frozen-model loading, cutoff scoring, restoration, and clean reset all passed. The fixture and real checks establish behavior for this one aggregate replay. The test uses simulated availability, and the committed [streaming contracts](../CONTRACTS.md#historical-replay-and-streaming-contracts) still cover broader replay, recovery, and scoring behavior. See the [Runbook](../RUNBOOK.md#january-midtown-center-kafka-replay) for the pilot entry point. After verification, `docker compose -f compose.replay.yaml stop --timeout 15 kafka` stopped the isolated broker and the second run's output remained on disk. Changes and artifacts are local. No commit or push was made.
