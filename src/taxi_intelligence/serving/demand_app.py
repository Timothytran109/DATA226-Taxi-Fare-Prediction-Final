"""Demand-only API entry point for the historical forecast route."""

import argparse
import logging
import os

import uvicorn
from fastapi import FastAPI

from taxi_intelligence.serving.demand_results import (
    DEFAULT_COMPARISON,
    PATH_ENV,
    DemandArtifactError,
    DemandResults,
    load_comparison,
)
from taxi_intelligence.serving.routes.demand import create_demand_router


def create_app(results: DemandResults) -> FastAPI:
    app = FastAPI(title="NYC Taxi Intelligence: historical demand forecasts")
    app.include_router(create_demand_router(results))
    return app


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args(argv)
    path = os.environ.get(PATH_ENV) or DEFAULT_COMPARISON
    try:
        results = load_comparison(path)
    except DemandArtifactError as error:
        logging.error("%s (set %s to the comparison directory)", error, PATH_ENV)
        return 1
    print(f"Loaded {len(results.rows)} demand results from {path}", flush=True)
    uvicorn.run(create_app(results), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
