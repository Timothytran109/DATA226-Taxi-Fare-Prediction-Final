"""Stream a manifest-selected source into immutable local data with a receipt."""

import hashlib
import http.client
import json
import os
import re
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pyarrow.parquet as pq

CHUNK = 1024 * 1024
TRANSIENT = {408, 429, 500, 502, 503, 504}


class IngestionError(RuntimeError):
    """An acquisition cannot safely proceed; do not overwrite output."""


def load_manifest(path):
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    required = {
        "dataset",
        "intended_month",
        "official_source_page",
        "url",
        "destination",
    }
    if record.get("manifest_version") != 1 or not required <= record.keys():
        raise IngestionError("Unsupported/incomplete source manifest")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", record["intended_month"]):
        raise IngestionError("Manifest month must be YYYY-MM")
    if not record["url"].startswith("https://"):
        raise IngestionError("Source URL must use HTTPS")
    parts = PurePosixPath(record["destination"]).parts
    if (
        not parts
        or parts[0] != "data"
        or ".." in parts
        or "\\" in record["destination"]
    ):
        raise IngestionError("Destination must be repository-relative under data/")
    return record


def file_facts(path):
    """Bounded memory hash plus footer/schema inspection; no row rewriting."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(CHUNK), b""):
            digest.update(block)
    try:
        with Path(path).open("rb") as stream, pq.ParquetFile(stream) as parquet:
            metadata = parquet.metadata
            return {
                "bytes": Path(path).stat().st_size,
                "sha256": digest.hexdigest(),
                "metadata_rows": metadata.num_rows,
                "row_groups": metadata.num_row_groups,
                "schema": [
                    {"name": f.name, "type": str(f.type), "nullable": f.nullable}
                    for f in parquet.schema_arrow
                ],
            }
    except Exception as exc:
        raise IngestionError(f"Invalid/unreadable Parquet metadata: {path}") from exc


def publish_no_replace(temporary, final):
    """Atomic exclusive publication on a single filesystem, never rename-overwrite."""
    os.link(temporary, final)
    Path(temporary).unlink()


def download(
    url, target, *, timeout=30, attempts=3, opener=urlopen, sleeper=time.sleep
):
    if timeout <= 0 or not 1 <= attempts <= 5:
        raise IngestionError("Timeout must be positive and attempts between 1 and 5")
    for attempt in range(attempts):
        try:
            request = Request(url, headers={"User-Agent": "NYCTaxiIntelligence/0.1"})
            with opener(request, timeout=timeout) as response, target.open("wb") as out:
                if response.status != 200:
                    raise IngestionError(f"Expected HTTP 200, got {response.status}")
                count = 0
                while block := response.read(CHUNK):
                    out.write(block)
                    count += len(block)
                length = response.headers.get("Content-Length")
                if length is not None and count != int(length):
                    raise http.client.IncompleteRead(b"", int(length) - count)
                out.flush()
                os.fsync(out.fileno())
                return {
                    "response_url": response.geturl(),
                    "status": response.status,
                    "headers": {
                        k: response.headers[k]
                        for k in [
                            "Content-Length",
                            "Content-Type",
                            "ETag",
                            "Last-Modified",
                            "Date",
                        ]
                        if k in response.headers
                    },
                }
        except HTTPError as exc:
            exc.close()
            if exc.code not in TRANSIENT:
                raise IngestionError(f"HTTP {exc.code}: {url}") from exc
            error = exc
        except (
            URLError,
            TimeoutError,
            http.client.HTTPException,
            ConnectionError,
        ) as exc:
            error = exc
        else:
            raise AssertionError("unreachable")
        if attempt + 1 == attempts:
            raise IngestionError(
                f"Download failed after {attempts} attempts: {url}: {error}"
            ) from error
        sleeper(min(2**attempt, 4))


def acquire(
    manifest_path,
    data_root,
    *,
    timeout=30,
    attempts=3,
    opener=urlopen,
    sleeper=time.sleep,
):
    manifest = load_manifest(manifest_path)
    root = Path(data_root).resolve()
    final = root.joinpath(*PurePosixPath(manifest["destination"]).parts[1:])
    if not final.resolve().is_relative_to(root):
        raise IngestionError("Destination escapes data root")
    final.parent.mkdir(parents=True, exist_ok=True)
    receipt = final.with_name(final.name + ".receipt.json")
    lock = final.with_name(final.name + ".lock")
    try:
        lock_stream = lock.open("x")
    except FileExistsError as exc:
        raise IngestionError(
            f"Destination locked: {lock}; inspect owner/stale state before recovery"
        ) from exc
    temporary = None
    receipt_temp = None
    try:
        with lock_stream:
            lock_stream.write(
                json.dumps(
                    {"pid": os.getpid(), "started_utc": datetime.now(UTC).isoformat()}
                )
            )
            lock_stream.flush()
            if final.exists() or receipt.exists():
                if not final.is_file() or not receipt.is_file():
                    raise IngestionError(
                        "Unverified file or orphan receipt; no overwrite/adoption. Inspect recovery policy."
                    )
                saved = json.loads(receipt.read_text(encoding="utf-8"))
                try:
                    retrieved = datetime.fromisoformat(saved["retrieved_at_utc"])
                    valid_history = (
                        retrieved.utcoffset() is not None
                        and retrieved.utcoffset().total_seconds() == 0
                        and saved["http"]["status"] == 200
                        and saved["http"]["response_url"].startswith("https://")
                        and isinstance(saved["http"]["headers"], dict)
                    )
                except (KeyError, TypeError, ValueError, AttributeError):
                    valid_history = False
                if (
                    saved.get("receipt_version") != 1
                    or saved.get("source") != manifest
                    or saved.get("local_path") != str(final)
                    or saved.get("facts") != file_facts(final)
                    or not valid_history
                ):
                    raise IngestionError(
                        "Existing file/receipt mismatch; preserve both and investigate"
                    )
                return {
                    "status": "reused",
                    "path": str(final),
                    "receipt": str(receipt),
                    "record": saved,
                }
            with tempfile.NamedTemporaryFile(
                prefix=".download-", suffix=".part", dir=final.parent, delete=False
            ) as temp:
                temporary = Path(temp.name)
            http = download(
                manifest["url"],
                temporary,
                timeout=timeout,
                attempts=attempts,
                opener=opener,
                sleeper=sleeper,
            )
            facts = file_facts(temporary)
            saved = {
                "receipt_version": 1,
                "source": manifest,
                "local_path": str(final),
                "retrieved_at_utc": datetime.now(UTC).isoformat(),
                "http": http,
                "facts": facts,
                "timestamp_coverage": "not assessed by acquisition; intended_month is source selection only",
                "authenticity": "HTTPS source selected from TLC page; local hash is not independent authenticity proof",
            }
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                prefix=".receipt-",
                suffix=".part",
                dir=final.parent,
                delete=False,
            ) as temp:
                receipt_temp = Path(temp.name)
                json.dump(saved, temp, indent=2)
                temp.write("\n")
                temp.flush()
                os.fsync(temp.fileno())
            publish_no_replace(temporary, final)
            publish_no_replace(receipt_temp, receipt)
            return {
                "status": "acquired",
                "path": str(final),
                "receipt": str(receipt),
                "record": saved,
            }
    finally:
        for path in [temporary, receipt_temp]:
            if path is not None:
                path.unlink(missing_ok=True)
        lock.unlink()
