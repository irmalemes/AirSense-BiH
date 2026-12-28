"""City metadata and overview endpoints."""

from fastapi import APIRouter

from airsense.api.repository import (
    get_latest_snapshots,
    list_cities,
)
from airsense.api.schemas import CityResponse

router = APIRouter(tags=["Cities"])


@router.get(
    "/cities",
    response_model=list[CityResponse],
)
def cities() -> list[dict]:
    """List all configured cities."""
    return list_cities()


@router.get("/overview")
def overview() -> dict:
    """Return latest available environmental snapshots."""
    records = get_latest_snapshots()

    return {
        "data_type": "modelled",
        "weather_data_type": "reanalysis",
        "air_quality_provider": "CAMS",
        "is_live": False,
        "available_cities": len(records),
        "records": records,
    }
