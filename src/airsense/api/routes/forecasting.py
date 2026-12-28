"""PM2.5 forecasting endpoints."""

import pandas as pd
from fastapi import APIRouter, HTTPException

from airsense.api.repository import fetch_all
from airsense.api.routes.analytics import CityID
from airsense.api.schemas import ForecastResponse
from airsense.ml.inference import generate_forecast, load_model_bundle

router = APIRouter(tags=["Forecasting"])


def load_city_history(city_id: str) -> pd.DataFrame:
    """Load recent historical context for feature engineering."""
    records = fetch_all(
        """
        SELECT
            city_id,
            timestamp_utc,
            pm25,
            pm10,
            no2,
            so2,
            co,
            o3,
            temperature,
            relative_humidity,
            wind_speed,
            wind_direction,
            precipitation,
            surface_pressure
        FROM gold.hourly_environment
        WHERE city_id = :city_id
          AND timestamp_utc >= (
              SELECT MAX(timestamp_utc) - INTERVAL '14 days'
              FROM gold.hourly_environment
              WHERE city_id = :city_id
          )
        ORDER BY timestamp_utc
        """,
        {"city_id": city_id},
    )

    return pd.DataFrame(records)


@router.get(
    "/cities/{city_id}/forecast",
    response_model=ForecastResponse,
)
def forecast(city_id: CityID) -> dict:
    """Generate a historical-origin 24-hour PM2.5 prediction."""
    try:
        bundle = load_model_bundle()

    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Final forecasting model is unavailable.",
        ) from exc

    history = load_city_history(city_id)

    if history.empty:
        raise HTTPException(
            status_code=404,
            detail="No historical data available for this city.",
        )

    try:
        return generate_forecast(
            history,
            city_id,
            bundle,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="Forecast cannot be generated from available data.",
        ) from exc
