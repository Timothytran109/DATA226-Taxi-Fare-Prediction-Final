"""Temporary standalone FastAPI app for fare serving and local verification."""

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from taxi_intelligence.serving.routes.fare import (
    DEFAULT_ARTIFACT_PATH,
    DEFAULT_ZONE_CONTRACT_PATH,
    DEFAULT_ZONE_LOOKUP_PATH,
    load_fare_estimator,
    router,
)


def _configured_path(environment_name: str, default: Path) -> Path:
    value = os.getenv(environment_name)
    return Path(value) if value else default


def create_app(
    artifact_path: Path | None = None,
    zone_lookup_path: Path | None = None,
    zone_contract_path: Path | None = None,
) -> FastAPI:
    configured_artifact_path = artifact_path or _configured_path(
        "TAXI_FARE_ARTIFACT_PATH",
        DEFAULT_ARTIFACT_PATH,
    )
    configured_zone_lookup_path = zone_lookup_path or _configured_path(
        "TAXI_ZONE_LOOKUP_PATH",
        DEFAULT_ZONE_LOOKUP_PATH,
    )
    configured_zone_contract_path = zone_contract_path or _configured_path(
        "TAXI_ZONE_CONTRACT_PATH",
        DEFAULT_ZONE_CONTRACT_PATH,
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.fare_estimator = load_fare_estimator(
            configured_artifact_path,
            configured_zone_lookup_path,
            configured_zone_contract_path,
        )
        yield

    application = FastAPI(
        title="NYC Taxi Fare Estimator API",
        lifespan=lifespan,
    )
    application.include_router(router)
    return application


app = create_app()
