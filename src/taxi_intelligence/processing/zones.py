"""Small official zone reference, with immutable acquisition evidence."""

import csv
import hashlib
import io
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from taxi_intelligence.ingestion.acquire import download, publish_no_replace


def read_lookup(path, contract):
    path = Path(path)
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("Zone reference exceeds bounded 1 MiB lookup limit")
    data = path.read_bytes()
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    if set(reader.fieldnames or []) != {
        "LocationID",
        "Borough",
        "Zone",
        "service_zone",
    }:
        raise ValueError("Unexpected zone lookup columns")
    rows, keys = [], set()
    for row in reader:
        key = int(row["LocationID"])
        if key in keys:
            raise ValueError(
                f"Duplicate lookup key {key}; join multiplication forbidden"
            )
        keys.add(key)
        borough, zone = row["Borough"].strip(), row["Zone"].strip()
        allowed = contract["geographic_boroughs"] + contract["non_geographic_boroughs"]
        if key <= 0 or borough not in allowed or not zone:
            raise ValueError(f"Unrecognized lookup category/key: {row}")
        rows.append(
            {
                **row,
                "LocationID": key,
                "geographic": borough in contract["geographic_boroughs"]
                and zone not in contract["non_geographic_zone_names"],
            }
        )
        if len(rows) > 5000:
            raise ValueError("Zone reference exceeds bounded 5000-key limit")
    if not rows:
        raise ValueError("Empty zone lookup")
    return rows, {
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "rows": len(rows),
        "geographic_rows": sum(r["geographic"] for r in rows),
    }


def acquire_zones(data_root, manifest, contract):
    root = Path(data_root).resolve()
    dest = root / "reference/taxi_zones/taxi_zone_lookup.csv"
    dest.parent.mkdir(parents=True, exist_ok=True)
    receipt = dest.with_name(dest.name + ".receipt.json")
    lock = dest.with_name(dest.name + ".lock")
    temporary = []
    # An existing/stale lock must be reviewed, not stolen.
    with lock.open("x") as stream:
        stream.write(
            json.dumps(
                {"pid": os.getpid(), "started_utc": datetime.now(UTC).isoformat()}
            )
        )
        stream.flush()
        try:
            if dest.exists() or receipt.exists():
                if not dest.is_file() or not receipt.is_file():
                    raise ValueError(
                        "Unverified zone file/orphan receipt; preserve and investigate"
                    )
                _, facts = read_lookup(dest, contract)
                saved = json.loads(receipt.read_text(encoding="utf-8"))
                if saved.get("source") != manifest or saved.get("facts") != facts:
                    raise ValueError("Zone file/receipt mismatch")
                return {"status": "reused", "path": str(dest), "receipt": str(receipt)}
            with tempfile.NamedTemporaryFile(
                dir=dest.parent, prefix=".zones-", suffix=".part", delete=False
            ) as temp:
                target = Path(temp.name)
                temporary.append(target)
            http = download(manifest["url"], target)
            _, facts = read_lookup(target, contract)
            saved = {
                "receipt_version": 1,
                "source": manifest,
                "local_path": str(dest),
                "retrieved_at_utc": datetime.now(UTC).isoformat(),
                "http": http,
                "facts": facts,
                "authenticity": "Local hash identifies bytes, not independent source authenticity",
            }
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=dest.parent,
                prefix=".zones-receipt-",
                suffix=".part",
                delete=False,
            ) as temp:
                receipt_temp = Path(temp.name)
                temporary.append(receipt_temp)
                json.dump(saved, temp, indent=2)
                temp.write("\n")
                temp.flush()
                os.fsync(temp.fileno())
            publish_no_replace(target, dest)
            publish_no_replace(receipt_temp, receipt)
            return {"status": "acquired", "path": str(dest), "receipt": str(receipt)}
        finally:
            for path in temporary:
                path.unlink(missing_ok=True)
            lock.unlink()


def main():
    import argparse
    import logging

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default="/app/data")
    args = parser.parse_args()
    try:
        config = Path("/app/configs")
        manifest = json.loads((config / "source-manifests/taxi-zones.json").read_text())
        contract = json.loads((config / "contracts/yellow-january-v1.json").read_text())
        print(json.dumps(acquire_zones(args.data_root, manifest, contract), indent=2))
    except Exception:
        logging.exception(
            "Zone acquisition failed; preserve existing reference and inspect lock/receipt"
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
