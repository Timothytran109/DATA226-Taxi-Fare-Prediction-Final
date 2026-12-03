# README Mermaid diagrams

## Identity and starting state

- Task: `readme-diagrams` (no issue number). Date: 2026-12-03. Owner: Tim, with Claude assisting.
- Purpose: add high-level diagrams of how the final project works to `README.md`.
- Branch `claude/confident-meitner-3a8s6x`, at `origin/main` `4bb3b55` (PRs #10 and #11 merged). Clean working tree at start. `README.md` had no diagrams.
- Scope: documentation only. No code, data, artifact or other document changed.

## Plan and acceptance criteria

1. Add a "How it works" section to `README.md` with Mermaid diagrams (GitHub renders them; they can be edited in mermaid.live).
2. Every fact in a diagram must match [Final results](../FINAL_RESULTS.md) or the code. Show the final scope only; mark the Kafka prototype as prototype and future work.
3. Check that each diagram parses and renders with the real Mermaid library, using the exact code committed in the README.

## Milestones and changes

Added seven diagrams in six sections: whole-project flow; the 2023 / January 2024 / February 2024 split; the cleaning funnel (44,282,376 raw, 43,871,310 accepted, 411,066 quarantined, with the two reasons that occurred); the demand and fare model comparisons with test MAE (two diagrams); the demo request flow (routes `/fullspan/demand/day`, `/fullspan/fare/estimate`, `/fullspan/demand/live`); and the dashed Kafka prototype. Also fixed a sentence in the README's System section that an earlier edit had left ungrammatical.

## Verification evidence

| Check | Outcome |
|---|---|
| Mermaid syntax | All seven blocks extracted from `README.md` parsed and rendered with the `mermaid` npm package in headless Chromium, no syntax errors |
| Layout | Rendered images of the diagrams were inspected for readability; the overview was changed to top-down and the model comparison split in two after the first render was too wide or awkward |
| Numbers | Counts, split dates, MAE values and routes were compared with `FINAL_RESULTS.md` and the dashboard and API code (tab names, routes, what the Live tab edits) |

Not tested: how GitHub's own Mermaid renderer displays them (its version may differ from the one used here); dark-mode appearance.

## Decisions and assumptions

No new decision. Assumption: GitHub's Mermaid support covers `flowchart`, `gantt`, `sequenceDiagram` and `classDef`, which it documents.

## Blockers and unresolved questions

None. If GitHub shows a diagram badly, record it here and simplify that diagram.

## Handoff and next steps

Complete for review. The README is the only changed file besides this log.
