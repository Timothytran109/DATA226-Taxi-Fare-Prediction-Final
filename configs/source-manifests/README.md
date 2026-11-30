# Versioned source manifests

Keep reviewable source manifests here, outside ignored `data/`. Commit manifests with the related ingestion change; do not put downloaded files or credentials here. No records or manifest schema are implemented yet.

Record source/file identity, acquisition time, bytes, local checksum, validation status, observed schema and expected/acquired coverage once agreed. Download metadata and a local hash support traceability/change detection; they do not establish authenticity without independently trusted evidence. No trusted upstream checksum/signature is claimed.

See [Contracts](../../docs/CONTRACTS.md#source-manifest-and-coverage) and [data guidance](../../data/README.md).
