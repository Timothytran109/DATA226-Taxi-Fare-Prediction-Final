"""Combined local demo API: fare estimates and historical demand forecasts.

Run from the repository root. Both artifacts load once before the server starts;
if either is missing or invalid, the combined app does not start.
"""

import argparse
import logging
import os
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from taxi_intelligence.serving import demand_results
from taxi_intelligence.serving.routes import fare
from taxi_intelligence.serving.routes.demand import create_demand_router

# demand_results defaults to the container mount; the combined app runs on the host.
DEFAULT_DEMAND_COMPARISON = demand_results.DEFAULT_COMPARISON.relative_to("/app")


def _configured(environment_name: str, default: Path) -> Path:
    return Path(os.getenv(environment_name) or default)


def create_app(
    fare_estimator: fare.FareEstimator,
    demand: demand_results.DemandResults,
) -> FastAPI:
    app = FastAPI(title="NYC Taxi Intelligence API")
    app.state.fare_estimator = fare_estimator
    app.include_router(fare.router)
    app.include_router(create_demand_router(demand))
    return app


def load_app() -> FastAPI:
    """Load both artifacts from their configured paths with the existing loaders."""
    estimator = fare.load_fare_estimator(
        _configured("TAXI_FARE_ARTIFACT_PATH", fare.DEFAULT_ARTIFACT_PATH),
        _configured("TAXI_ZONE_LOOKUP_PATH", fare.DEFAULT_ZONE_LOOKUP_PATH),
        _configured("TAXI_ZONE_CONTRACT_PATH", fare.DEFAULT_ZONE_CONTRACT_PATH),
    )
    results = demand_results.load_comparison(
        _configured(demand_results.PATH_ENV, DEFAULT_DEMAND_COMPARISON)
    )
    return create_app(estimator, results)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    try:
        app = load_app()
    except (OSError, ValueError, KeyError, demand_results.DemandArtifactError) as error:
        logging.error("Combined API startup failed: %s", error)
        return 1
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
