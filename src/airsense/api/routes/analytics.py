"""Historical environmental analytics endpoints."""

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from airsense.api.dependencies import require_city
from airsense.api.repository import fetch_all

router = APIRouter(tags=["Historical Analytics"])

CityID = Annotated[str, Depends(require_city)]

VIEWS = {
    "hourly": ("gold.hourly_environment", "timestamp_utc"),
    "daily": ("gold.daily_city_statistics", "date_utc"),
    "monthly": ("gold.monthly_city_statistics", "month_utc"),
    "comparison": (
        "gold.observed_modelled_comparison",
        "timestamp_utc",
    ),
}


def validate_period(
    start_date: date,
    end_date: date,
) -> None:
    """Validate the requested historical period."""
    if end_date < start_date:
        raise HTTPException(
            status_code=422,
            detail="End date must not precede start date.",
        )

    if (end_date - start_date).days > 1095:
        raise HTTPException(
            status_code=422,
            detail="Requested period exceeds three years.",
        )


def get_historical_records(
    city_id: str,
    aggregation: str,
    start_date: date,
    end_date: date,
    limit: int,
    offset: int = 0,
) -> dict:
    """Retrieve bounded historical records."""
    validate_period(start_date, end_date)

    view, time_column = VIEWS[aggregation]

    records = fetch_all(
        f"""
        SELECT *
        FROM {view}
        WHERE city_id = :city_id
          AND {time_column} >= :start_date
          AND {time_column} < :end_date
        ORDER BY {time_column}
        LIMIT :limit OFFSET :offset
        """,
        {
            "city_id": city_id,
            "start_date": start_date,
            "end_date": end_date + timedelta(days=1),
            "limit": limit + 1,
            "offset": offset,
        },
    )

    has_more = len(records) > limit
    records = records[:limit]

    return {
        "city_id": city_id,
        "aggregation": aggregation,
        "start_date": start_date,
        "end_date": end_date,
        "timezone": "UTC",
        "data_type": ("observed_vs_modelled" if aggregation == "comparison" else "modelled"),
        "is_live": False,
        "count": len(records),
        "offset": offset,
        "has_more": has_more,
        "records": records,
    }


@router.get("/cities/{city_id}/hourly")
def hourly(
    city_id: CityID,
    start_date: date = date(2024, 1, 1),
    end_date: date = date(2025, 12, 31),
    limit: Annotated[int, Query(ge=1, le=20000)] = 20000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Return hourly environmental records."""
    return get_historical_records(city_id, "hourly", start_date, end_date, limit, offset)


@router.get("/cities/{city_id}/daily")
def daily(
    city_id: CityID,
    start_date: date = date(2024, 1, 1),
    end_date: date = date(2025, 12, 31),
    limit: Annotated[int, Query(ge=1, le=2000)] = 1000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Return daily environmental statistics."""
    return get_historical_records(city_id, "daily", start_date, end_date, limit, offset)


@router.get("/cities/{city_id}/monthly")
def monthly(
    city_id: CityID,
    start_date: date = date(2024, 1, 1),
    end_date: date = date(2025, 12, 31),
    limit: Annotated[int, Query(ge=1, le=120)] = 120,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Return monthly environmental statistics."""
    return get_historical_records(city_id, "monthly", start_date, end_date, limit, offset)


@router.get("/cities/{city_id}/comparison")
def comparison(
    city_id: CityID,
    start_date: date = date(2024, 1, 1),
    end_date: date = date(2025, 12, 31),
    limit: Annotated[int, Query(ge=1, le=20000)] = 20000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Compare valid station measurements with CAMS data."""
    return get_historical_records(city_id, "comparison", start_date, end_date, limit, offset)
