# Final report (IEEE format)

## Identity and starting state

- Task: write the DATA 226 final report in IEEE format, with the GitHub link, and check the README against the course guidelines. No GitHub issue.
- Date: 2026-12-10. Requested by Tim; drafted with an AI assistant.
- Branch `claude/sweet-lamport-jmk4t8`, starting from `main` at `f4a25ea`. Clean working tree.

## Plan and acceptance criteria

- The report has every section the guidelines require: abstract, problem statement, requirements, specifications, system diagram, field-level table structures (fields, types, constraints) for all tables, results, future work, conclusion, references and the GitHub link.
- Every number traces to [Final results](../FINAL_RESULTS.md) or to repository code. No invented results or citations.
- Deliverable is shareable as a Google Doc, so the layout is IEEE single-column (the guidelines allow single or double column; Google Docs handles one column far more reliably).

## Milestones and changes

- `reports/final/make_figures.py`: draws Fig. 1 (system architecture) and Fig. 2 (demand test MAE by zone volume, relative to the weekly baseline) from figures in Final results §6.
- `reports/final/build_report.py`: builds `NYC_Taxi_Intelligence_Final_Report.docx` (16 tables, 2 figures, 14 references).
- `README.md`: links the report; replaces the stale "Docker run pending" note with the verified clean Docker rerun (Final results §12); describes `reports/final/`.
- The .docx was uploaded to Tim's Google Drive as a Google Doc (private to Tim until he shares it).

## Verification evidence

- Rebuilt the report and rendered it to PDF with LibreOffice 24.2: 12 pages; tables and figures inspected visually.
- Recomputed sums from the Final results per-month table: 2023 accepted rows 37,922,304; raw total 44,282,376; ratios 1.20 (GBT vs. weekly, busiest zones) and 1.82 (linear vs. weekly, quietest zones).
- Citation details for [5], [8] and [9] were checked by web search on 2026-12-10. [3], [4], [6], [7] are standard references not re-checked online.
- Not checked: how the Google Doc renders in Google Docs itself (the uploaded file converted, 382,695 bytes); the unit test suite was not rerun for this documentation-only change.

## Decisions and assumptions

- Byline lists Timothy Tran and Kaushik Hariharan only, at Tim's request. The contribution table follows the final presentation deck (slide 16). `README.md` and `docs/PROJECT.md` still list a third member; that is unchanged and is a team decision.
- The abstract label uses "Abstract." instead of IEEE's em dash, by author preference.
- The holiday explanation for the validation-to-test drop and the route-interaction explanation for the fare result are stated in the report as untested hypotheses.

## Handoff and next steps

- Tim and Kaushik review the Google Doc, then export to PDF from Google Docs for submission.
- Optional: add a university affiliation line under the byline.
