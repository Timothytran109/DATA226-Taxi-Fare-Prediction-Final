# January trip validation contract v1

Recorded **before implementation** on 2026-12-01 under the user's explicit authorization. Machine-readable authority: [yellow-january-v1.json](../configs/contracts/yellow-january-v1.json). This is pickup eligibility and preservation, not a prediction-target or feature contract.

## Routing and source schema

Require `tpep_pickup_datetime` with Spark `timestamp_ntz` type and integral `PULocationID`. Unsupported eligibility-column types fail dataset preflight rather than silently cast/convert source values. Within that schema a usable timestamp is a non-null NTZ value. Require it within `[2024-01-01, 2024-02-01)` and the pickup zone to map to a geographic row of the official lookup. Every source row occurrence is routed exactly once to accepted or quarantine, including identical rows. No trip ID/hash key or deduplication is introduced.

Rejection array can contain overlapping timestamp and location reasons:

- `PICKUP_TIMESTAMP_MISSING`: null pickup timestamp (unusable within the required NTZ schema).
- `PICKUP_OUTSIDE_MONTH`: non-null pickup before January 1 or at/after February 1.
- `PICKUP_ZONE_MISSING`: null pickup location.
- `PICKUP_ZONE_UNMAPPED`: non-null location absent from the unique official lookup.
- `PICKUP_ZONE_NON_GEOGRAPHIC`: matched lookup category without a geographic taxi zone.

Accepted rows have an empty rejection array; quarantine rows have at least one reason. Preserve original field values/types and unrelated nulls. Add only `rejection_reasons` (array of strings), `quality_flags` (array of strings), `pickup_zone_status` (string), `source_sha256`, `validation_contract` and `validation_run_id` (strings). Run ID is constant per batch, never an individual-trip identifier.

## Zone lookup

The [official TLC page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) links the [CSV lookup](https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv); the [versioned source manifest](../configs/source-manifests/taxi-zones.json) selects it. No existing lookup was present. Inspection found 265 rows, with geographic borough categories Bronx, Brooklyn, EWR, Manhattan, Queens and Staten Island. ID 264 has Borough `Unknown`, Zone `N/A`; ID 265 has Borough `N/A`, Zone `Outside of NYC`. Classify those categories as non-geographic. Newark Airport (EWR) is a geographic TLC zone; do not reject it merely for being outside the five NYC boroughs. Geography is defined by reference borough categories and the contract's placeholder-zone list, not an ID range. Unrecognized borough categories fail preflight for review. `service_zone` is preserved reference metadata, not an eligibility requirement.

Validate required lookup columns, non-null integer keys and uniqueness **before** joins; duplicate keys fail, never deduplicate the reference to hide multiplication. Record source URL/retrieval/HTTP metadata, bytes/hash and reference counts in an ignored sibling receipt using existing download/publication helpers. A local checksum is not independent authenticity proof; the current reference retrieval is not claimed to be a historical 2024 boundary snapshot.

## Quality observations, not rejection rules

Flag exact zero distance, negative distance, missing distance and non-finite distance independently. Retain zero and distances over 20 miles when pickup eligibility passes; 20 was a chart limit, not a processing cutoff. Profile finite minimum/maximum and approximate median/95th/99th percentiles to expose unusually large values without inventing an anomaly threshold. Flag missing drop-off and drop-off preceding pickup, without rejecting for them. No speed/fare/duration/distance cutoff, imputation or blanket dropna. Report per-column nulls and flag counts, including within accepted rows.

Preserve timezone-free NTZ values. Session UTC is deterministic execution configuration, not a conversion to UTC instants. **New York local time is proposed and unverified**; verify it and DST behavior before broader/year-round processing.

## Outputs, report and reuse

Initial layout: `data/processed/yellow/year=2024/month=01/v1/batch=<identity-prefix>/` containing `accepted/`, `quarantine/` and `report.json`. This path is distinct from raw/reference data and ignored by Git. Identity includes raw bytes/receipt, lookup bytes/receipt, contract contents, processor code and relevant runtime/configuration. Compare the full identity before reuse; the prefix labels a batch, not a trip.

Acquire an exclusive batch lock, write to a unique owned staging directory, then read back and verify counts/types/eligibility/reason coverage and **bidirectional exceptAll** on all original source fields. This multiset check preserves every identical row occurrence without a synthetic trip key. Enforce accepted + quarantined = input and no lookup join multiplication. Never collect source rows to the driver, except bounded previews.

Reserve the final batch directory exclusively; move only this run's validated outputs into it and publish the report last as the completion marker. No append or overwrite mode on a published dataset. Interrupted/missing-report batches fail closed; inspect active runs and quarantine incomplete artifacts manually, without broad deletion. Normal failure cleans only this run's owned staging directory/lock. Reruns require identity + file inventory hash agreement, and repeat readback validation without writing outputs/report. Preserve original run information and return a separate reuse status. This cooperative local-filesystem publication is not a power-loss/distributed transaction guarantee.

Report version 1 records source/contract/lookup identity, run/configuration, input/accepted/quarantine counts, overlapping reason counts, zone statuses and non-geographic ID counts, per-column nulls, quality flags, finite-distance observations and preservation/readback assertions. Inventory hashes identify generated artifacts; they are never trip identifiers. Runtime results and commands are recorded in [Runbook](RUNBOOK.md) and the [task worklog](worklogs/january-trip-validation.md).

February has a separate v1 contract with the same eligibility and preservation rules and February pickup bounds. See the [February pilot](worklogs/february-ingestion-validation-pilot.md).
