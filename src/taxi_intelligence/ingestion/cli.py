"""CLI for manifest-selected acquisition, with explicit errors and exit status."""

import argparse
import json
import logging

from taxi_intelligence.ingestion.acquire import acquire


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", default="/app/configs/source-manifests/yellow-2024-01.json"
    )
    parser.add_argument("--data-root", default="/app/data")
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        result = acquire(
            args.manifest, args.data_root, timeout=args.timeout, attempts=args.attempts
        )
    except Exception:
        logging.exception(
            "Ingestion failed; preserve final files/receipts and inspect the recovery policy"
        )
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
