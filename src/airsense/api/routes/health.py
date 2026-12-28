"""Application health and readiness endpoints."""

import logging

from fastapi import APIRouter, Response, status
from sqlalchemy.exc import SQLAlchemyError

from airsense import __version__
from airsense.api.repository import check_database_connection
from airsense.api.schemas import (
    HealthResponse,
    ReadinessResponse,
)

router = APIRouter(tags=["Health"])

logger = logging.getLogger(__name__)


@router.get(
    "/health",
    response_model=HealthResponse,
)
def health() -> HealthResponse:
    """Report application liveness."""
    return HealthResponse(
        version=__version__,
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={503: {"model": ReadinessResponse}},
)
def readiness(
    response: Response,
) -> ReadinessResponse:
    """Report database connectivity."""
    try:
        connected = check_database_connection()

    except SQLAlchemyError:
        logger.exception("Database readiness check failed.")

        connected = False

    if not connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

        return ReadinessResponse(
            status="unavailable",
            database="unavailable",
        )

    return ReadinessResponse(
        status="ready",
        database="connected",
    )
