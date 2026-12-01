"""Small Parquet fixtures and mocked HTTP; no real TLC/network mutation."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

import pyarrow as pa
import pyarrow.parquet as pq

from taxi_intelligence.ingestion.acquire import (
    IngestionError,
    acquire,
    publish_no_replace,
)


class Response(io.BytesIO):
    status = 200

    def __init__(self, data, length=None):
        super().__init__(data)
        self.headers = {
            "Content-Length": str(len(data) if length is None else length),
            "ETag": '"test"',
        }

    def geturl(self):
        return "https://example.test/file.parquet"


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.manifest = self.root / "source.json"
        self.source = {
            "manifest_version": 1,
            "dataset": "fixture",
            "intended_month": "2024-01",
            "official_source_page": "https://example.test/",
            "url": "https://example.test/file.parquet",
            "destination": "data/raw/yellow/year=2024/month=01/file.parquet",
        }
        self.manifest.write_text(json.dumps(self.source))
        output = pa.BufferOutputStream()
        pq.write_table(pa.table({"id": pa.array([1, 2], type=pa.int64())}), output)
        self.payload = output.getvalue().to_pybytes()
        self.data = self.root / "data"
        self.final = self.data / "raw/yellow/year=2024/month=01/file.parquet"
        self.receipt = self.final.with_name("file.parquet.receipt.json")
        self.opener = Mock(side_effect=lambda *a, **k: Response(self.payload))

    def run_acquire(self, **kwargs):
        return acquire(
            self.manifest,
            self.data,
            opener=self.opener,
            sleeper=lambda _: None,
            **kwargs,
        )

    def assert_no_final(self):
        self.assertFalse(self.final.exists())
        self.assertFalse(self.receipt.exists())
        self.assertFalse(list(self.data.rglob("*.part")))
        self.assertFalse(list(self.data.rglob("*.lock")))

    def test_success_then_reuse_preserves_receipt_without_http(self):
        first = self.run_acquire()
        receipt = self.receipt.read_bytes()
        self.assertEqual(first["status"], "acquired")
        self.assertEqual(first["record"]["facts"]["metadata_rows"], 2)
        self.opener.reset_mock()
        self.opener.side_effect = AssertionError("reuse must not open HTTP")
        reused = self.run_acquire()
        self.assertEqual(reused["status"], "reused")
        self.opener.assert_not_called()
        self.assertEqual(receipt, self.receipt.read_bytes())

    def test_invalid_parquet_never_published(self):
        self.opener.side_effect = lambda *a, **k: Response(b"not parquet")
        with self.assertRaisesRegex(IngestionError, "Parquet"):
            self.run_acquire()
        self.assert_no_final()

    def test_truncated_response_retries_then_fails(self):
        self.opener.side_effect = lambda *a, **k: Response(
            self.payload[:10], len(self.payload)
        )
        with self.assertRaisesRegex(IngestionError, "3 attempts"):
            self.run_acquire()
        self.assertEqual(self.opener.call_count, 3)
        self.assert_no_final()

    def test_transient_http_retries_bounded(self):
        self.opener.side_effect = HTTPError(
            self.source["url"], 503, "unavailable", {}, None
        )
        with self.assertRaisesRegex(IngestionError, "3 attempts"):
            self.run_acquire()
        self.assertEqual(self.opener.call_count, 3)
        self.assert_no_final()

    def test_permanent_http_no_retry(self):
        self.opener.side_effect = HTTPError(
            self.source["url"], 404, "missing", {}, None
        )
        with self.assertRaisesRegex(IngestionError, "HTTP 404"):
            self.run_acquire()
        self.assertEqual(self.opener.call_count, 1)
        self.assert_no_final()

    def test_transient_then_success(self):
        self.opener.side_effect = [URLError("interrupted"), Response(self.payload)]
        self.assertEqual(self.run_acquire()["status"], "acquired")
        self.assertEqual(self.opener.call_count, 2)

    def test_partial_stream_failure_cleans_temporary(self):
        response = Response(self.payload)
        response.read = Mock(
            side_effect=[b"partial", ConnectionResetError("interrupted")]
        )
        self.opener.side_effect = None
        self.opener.return_value = response
        with self.assertRaises(IngestionError):
            self.run_acquire(attempts=1)
        self.assert_no_final()

    def test_receipt_mismatch_preserves_both(self):
        self.run_acquire()
        record = json.loads(self.receipt.read_text())
        record["facts"]["sha256"] = "wrong"
        self.receipt.write_text(json.dumps(record))
        before = (self.final.read_bytes(), self.receipt.read_bytes())
        with self.assertRaisesRegex(IngestionError, "mismatch"):
            self.run_acquire()
        self.assertEqual(before, (self.final.read_bytes(), self.receipt.read_bytes()))

    def test_existing_unverified_file_preserved(self):
        self.final.parent.mkdir(parents=True)
        self.final.write_bytes(self.payload)
        with self.assertRaisesRegex(IngestionError, "Unverified"):
            self.run_acquire()
        self.opener.assert_not_called()
        self.assertEqual(self.payload, self.final.read_bytes())
        self.assertFalse(self.receipt.exists())

    def test_file_mismatch_preserves_both(self):
        self.run_acquire()
        pq.write_table(pa.table({"id": pa.array([9, 8], type=pa.int64())}), self.final)
        before = (self.final.read_bytes(), self.receipt.read_bytes())
        with self.assertRaisesRegex(IngestionError, "mismatch"):
            self.run_acquire()
        self.assertEqual(before, (self.final.read_bytes(), self.receipt.read_bytes()))

    def test_invalid_retrieval_history_is_not_verified_reuse(self):
        self.run_acquire()
        record = json.loads(self.receipt.read_text())
        record["retrieved_at_utc"] = "unknown"
        self.receipt.write_text(json.dumps(record))
        with self.assertRaisesRegex(IngestionError, "mismatch"):
            self.run_acquire()

    def test_orphan_receipt_blocks_download(self):
        self.final.parent.mkdir(parents=True)
        self.receipt.write_text("{}")
        with self.assertRaisesRegex(IngestionError, "orphan"):
            self.run_acquire()
        self.opener.assert_not_called()

    def test_truncated_parquet_footer_is_not_published(self):
        self.opener.side_effect = lambda *a, **k: Response(self.payload[:-8])
        with self.assertRaisesRegex(IngestionError, "Parquet"):
            self.run_acquire()
        self.assert_no_final()

    def test_publication_failure_before_final_can_retry(self):
        with (
            patch(
                "taxi_intelligence.ingestion.acquire.publish_no_replace",
                side_effect=OSError("interrupted"),
            ),
            self.assertRaises(OSError),
        ):
            self.run_acquire()
        self.assert_no_final()
        self.assertEqual(self.run_acquire()["status"], "acquired")

    def test_destination_collision_never_overwrites(self):
        def collide(temp, final):
            final.write_bytes(b"another writer")
            publish_no_replace(temp, final)

        with (
            patch(
                "taxi_intelligence.ingestion.acquire.publish_no_replace",
                side_effect=collide,
            ),
            self.assertRaises(FileExistsError),
        ):
            self.run_acquire()
        self.assertEqual(b"another writer", self.final.read_bytes())
        self.assertFalse(self.receipt.exists())

    def test_crash_between_final_and_receipt_requires_review(self):
        def fail_receipt(temp, final):
            if final.name == self.receipt.name:
                raise OSError("simulated receipt publication crash")
            publish_no_replace(temp, final)

        with (
            patch(
                "taxi_intelligence.ingestion.acquire.publish_no_replace",
                side_effect=fail_receipt,
            ),
            self.assertRaises(OSError),
        ):
            self.run_acquire()
        self.assertEqual(self.payload, self.final.read_bytes())
        self.assertFalse(self.receipt.exists())
        with self.assertRaisesRegex(IngestionError, "Unverified"):
            self.run_acquire()

    def test_lock_excludes_concurrent_or_stale_run(self):
        self.final.parent.mkdir(parents=True)
        lock = self.final.with_name("file.parquet.lock")
        lock.write_text("owner evidence")
        with self.assertRaisesRegex(IngestionError, "locked"):
            self.run_acquire()
        self.assertEqual(lock.read_text(), "owner evidence")
        self.opener.assert_not_called()

    def test_manifest_path_escape_rejected(self):
        self.source["destination"] = "data/../secret.parquet"
        self.manifest.write_text(json.dumps(self.source))
        with self.assertRaisesRegex(IngestionError, "relative"):
            self.run_acquire()


if __name__ == "__main__":
    unittest.main()
