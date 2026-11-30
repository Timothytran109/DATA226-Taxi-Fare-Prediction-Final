# Local data and provenance

NYC TLC Yellow Taxi records are the accepted source. Use the [TLC source reference](../README.md#data-source) as a starting point; no download or source verification was performed during documentation bootstrap. Develop on a small subset before expanding. Final period, files, measured size, and local dataset locations remain TBD.

Keep these logical layers separate; the names describe roles and are not approved directory paths or file formats:

- **Raw:** unchanged downloaded files, source coverage/integrity evidence, and relevant zone lookup/version.
- **Cleaned:** Spark-normalized records and quality/reconciliation evidence produced from raw inputs.
- **Derived:** common/task features, zone-hour aggregates, chronological splits, and any prediction outputs needed by the accepted workflow.

Do not overwrite raw inputs. Define output write/rerun behavior before generating cleaned or derived data. Record where each output came from and which configuration/code produced it.

The source manifest's format and physical location remain TBD. Its eventual contract must capture provenance, selected versus missing/partial coverage, checksums, acquisition evidence, observed schema, and lookup references; see [Contracts](../docs/CONTRACTS.md). Do not infer genuine zero pickups from missing files or invent a natural trip primary key.

Large downloaded/generated datasets must stay out of Git. Existing root ignore rules exclude contents of `data/` except this README; verify new storage locations remain ignored before staging. Share acquisition/provenance instructions and small appropriate test fixtures instead of data dumps. Do not store credentials or sensitive data in documentation or worklogs.

Acquisition, processing, and verification procedures are [pending in the runbook](../docs/RUNBOOK.md); no setup commands or final storage layout are asserted here.
