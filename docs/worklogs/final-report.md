# Final report (IEEE format)

## Identity and starting state

- Task: write the DATA 226 final report in IEEE format, with the GitHub link, and check the README against the course guidelines. No GitHub issue.
- Date: 2026-12-10. Requested by Tim; drafted with an AI assistant.
- Branch `claude/sweet-lamport-jmk4t8`, starting from `main` at `f4a25ea`. Clean working tree.

## Plan and acceptance criteria

- The report has every section the guidelines require: abstract, problem statement, requirements, specifications, system diagram, field-level table structures (fields, types, constraints) for all tables, results, future work, conclusion, references and the GitHub link.
- Every number traces to [Final results](../FINAL_RESULTS.md) or to repository code. No invented results or citations.
- Deliverable is shareable as a Google Doc. First draft was IEEE single-column; Tim then asked for double-column (allowed by the guidelines), so the text and tables were compressed to fit 3.45-inch columns.

## Milestones and changes

- `reports/final/make_figures.py`: draws Fig. 1 (system architecture) and Fig. 2 (demand test MAE by zone volume, relative to the weekly baseline) from figures in Final results §6.
- `reports/final/build_report.py`: builds `NYC_Taxi_Intelligence_Final_Report.docx`, double-column (15 tables, 2 figures, 14 references; Fig. 1 spans both columns through continuous section breaks).
- `README.md`: links the report; replaces the stale "Docker run pending" note with the verified clean Docker rerun (Final results §12); describes `reports/final/`.
- The .docx was uploaded to Tim's Google Drive as a Google Doc (private to Tim until he shares it). Earlier single-column and layout-test copies were moved to Drive trash.

## Verification evidence

- Double-column version: rendered with LibreOffice 24.2 (6 pages), then uploaded to Google Docs and exported back to PDF to check Google's own layout (6 pages). Google Docs ignores keep-with-next on tables, so the first upload split Tables I, II, VI and X across columns; text and cell wording were tightened until the Google export showed every table whole. Edits in Google Docs will reflow this, so a table can split again after later edits.
- Recomputed sums from the Final results per-month table: 2023 accepted rows 37,922,304; raw total 44,282,376; ratios 1.20 (GBT vs. weekly, busiest zones) and 1.82 (linear vs. weekly, quietest zones).
- Citation details for [5], [8] and [9] were checked by web search on 2026-12-10. [3], [4], [6], [7] are standard references not re-checked online.
- Not checked: the unit test suite was not rerun for this documentation-only change (CI ran it on the PR and passed).

## Decisions and assumptions

- Byline lists Timothy Tran and Kaushik Hariharan only, at Tim's request. The contribution table follows the final presentation deck (slide 16). `README.md` and `docs/PROJECT.md` still list a third member; that is unchanged and is a team decision.
- The abstract label uses "Abstract." instead of IEEE's em dash, by author preference.
- The holiday explanation for the validation-to-test drop and the route-interaction explanation for the fare result are stated in the report as untested hypotheses.

## Handoff and next steps

- Tim and Kaushik review the Google Doc, then export to PDF from Google Docs for submission.
- Optional: add a university affiliation line under the byline.
