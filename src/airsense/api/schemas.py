"""Response schemas for the AirSense REST API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Application liveness response."""

    status: Literal["healthy"] = "healthy"
    service: str = "AirSense BiH API"
    version: str


class ReadinessResponse(BaseModel):
    """Database readiness response."""

    status: Literal["ready", "unavailable"]
    database: Literal["connected", "unavailable"]


class CityResponse(BaseModel):
    """Configured city metadata."""

    id: str
    name: str
    country_code: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timezone: str


class ForecastResponse(BaseModel):
    """Historical-origin PM2.5 forecast."""

    city_id: str
    model_name: str
    origin_timestamp_utc: datetime
    target_timestamp_utc: datetime
    forecast_horizon_hours: int
    predicted_pm25: float = Field(ge=0)
    current_pm25: float = Field(ge=0)
    persistence_baseline: float = Field(ge=0)
    seasonal_naive_baseline: float = Field(ge=0)
    unit: str
    target_data_type: Literal["modelled"]
    target_provider: str
    forecast_type: Literal["historical_origin"]
    is_live_forecast: Literal[False]


class ErrorResponse(BaseModel):
    """Standard API error response."""

    detail: str
