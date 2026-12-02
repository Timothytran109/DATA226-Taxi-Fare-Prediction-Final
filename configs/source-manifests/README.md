# Versioned source manifests

Keep reviewable source manifests here, outside ignored `data/`. Commit manifests with the related ingestion change; do not put downloaded files or credentials here. The initial January 2024 record is [yellow-2024-01.json](yellow-2024-01.json), using manifest version 1; [Ingestion contract](../../docs/INGESTION.md) defines receipt, reuse and recovery behavior.

Record source/file identity, acquisition time, bytes, local checksum, validation status, observed schema and expected/acquired coverage once agreed. Download metadata and a local hash support traceability/change detection; they do not establish authenticity without independently trusted evidence. No trusted upstream checksum/signature is claimed.

See [Contracts](../../docs/CONTRACTS.md#source-manifest-and-coverage) and [data guidance](../../data/README.md).

The January and February Yellow Taxi manifests and Taxi Zone lookup are the verified pilot inputs. See the [Runbook](../../docs/RUNBOOK.md#raw-data-reproduction).
