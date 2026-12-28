"""AirSense BiH REST API application."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from airsense import __version__
from airsense.api.routes import (
    analytics,
    anomalies,
    cities,
    forecasting,
    health,
    models,
    monitoring,
)

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the API application."""
    application = FastAPI(
        title="AirSense BiH API",
        description=(
            "Environmental intelligence and air quality "
            "analytics platform for Bosnia and Herzegovina. "
            "Provides historical analytics, modelled air "
            "quality data, observed station comparisons, "
            "forecasting and anomaly detection."
        ),
        version=__version__,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.include_router(health.router)

    for router in (
        cities.router,
        analytics.router,
        forecasting.router,
        anomalies.router,
        models.router,
        monitoring.router,
    ):
        application.include_router(
            router,
            prefix="/api/v1",
        )

    @application.exception_handler(SQLAlchemyError)
    async def database_error_handler(
        request: Request,
        exc: SQLAlchemyError,
    ) -> JSONResponse:
        """Handle database errors without exposing internals."""
        logger.error(
            "Database request failed: %s",
            request.url.path,
            exc_info=exc,
        )

        return JSONResponse(
            status_code=503,
            content={
                "detail": ("Database service temporarily unavailable."),
            },
        )

    @application.get("/", tags=["General"])
    def root() -> dict:
        """Return service metadata."""
        return {
            "service": "AirSense BiH API",
            "version": __version__,
            "documentation": "/docs",
            "health": "/health",
            "readiness": "/ready",
        }

    return application


app = create_app()
