import unittest
from pathlib import Path

from taxi_intelligence.experiments.mlflow_import import (
    RunSpec,
    SourceReport,
    _report_audit,
)


class ReportAuditTests(unittest.TestCase):
    def test_audit_identifies_missing_and_unexpected_fields(self) -> None:
        missing, unexpected, missing_required = _report_audit(
            {"identity": {}, "new_field": 1},
            {"identity", "report_version"},
            {"identity.input"},
        )

        self.assertEqual(missing, ["report_version"])
        self.assertEqual(unexpected, ["new_field"])
        self.assertEqual(missing_required, ["identity.input"])

    def test_source_report_change_changes_run_fingerprint(self) -> None:
        first_report = SourceReport(
            alias="weekly",
            path=Path(__file__),
            relative_path="report.json",
            content=b'{"mae": 1}',
            data={},
        )
        second_report = SourceReport(
            alias="weekly",
            path=Path(__file__),
            relative_path="report.json",
            content=b'{"mae": 2}',
            data={},
        )

        def spec(report: SourceReport) -> RunSpec:
            return RunSpec("weekly_demand", (report,), {}, {}, {})

        self.assertNotEqual(
            spec(first_report).fingerprint, spec(second_report).fingerprint
        )


if __name__ == "__main__":
    unittest.main()
