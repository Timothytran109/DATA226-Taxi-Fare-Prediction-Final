# Local demo rehearsal

## Starting state and plan

2026-12-02, branch `tim/data-profiling`, base `d6ea3997e49289e8ef1aab3da9ad043cc62ffdcb`. Existing API and demand Streamlit processes already hold the default ports. Use spare local ports for this rehearsal and preserve the existing processes and other owners' source.

Read the [combined API](../handoffs/combined-api.md), [fare UI](../handoffs/fare-ui.md), [fare integration](../handoffs/fare-serving.md#fastapi-and-streamlit-integration--2026-12-02), [demand UI](../handoffs/demand-ui.md), and [Kafka replay](january-kafka-replay.md) handoffs. Update the requested demand caption, launch the documented entry points, submit both forms against the combined API, and rehearse the scoped Kafka reset and replay. Record observed outputs, evidence limits, and a single demo sequence with a saved-results fallback in the Runbook.

## Follow-up evidence

The [publication rehearsal](teammate-publication.md#checks-actually-run) records live combined API and browser verification of both dashboard flows.
