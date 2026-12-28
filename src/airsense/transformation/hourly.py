"""Transform validated Open-Meteo payloads into Silver records."""

import math

import pandas as pd
from scripts.probe_historical_availability import (
    validate_historical_response,
)

AIR_QUALITY_SOURCE = "open_meteo_air_quality"
WEATHER_SOURCE = "open_meteo_weather_archive"

AIR_QUALITY_MAPPING = {
    "pm2_5": "pm25",
    "pm10": "pm10",
    "nitrogen_dioxide": "no2",
    "sulphur_dioxide": "so2",
    "carbon_monoxide": "co",
    "ozone": "o3",
}

WEATHER_MAPPING = {
    "temperature_2m": "temperature",
    "relative_humidity_2m": "relative_humidity",
    "wind_speed_10m": "wind_speed",
    "wind_direction_10m": "wind_direction",
    "precipitation": "precipitation",
    "surface_pressure": "surface_pressure",
}

SOURCE_MAPPINGS = {
    AIR_QUALITY_SOURCE: AIR_QUALITY_MAPPING,
    WEATHER_SOURCE: WEATHER_MAPPING,
}


class DataQualityError(ValueError):
    """Raised when a historical payload fails validation."""

    def __init__(self, quality: dict):
        self.quality = quality
        super().__init__("Historical payload failed quality checks.")


def transform_hourly(
    payload: dict,
    source_id: str,
    city_id: str,
    start_date: str,
    end_date: str,
    raw_response_id: int,
) -> tuple[list[dict], dict]:
    """Validate and normalize a historical API response."""
    if source_id not in SOURCE_MAPPINGS:
        raise ValueError(f"Unsupported historical source: {source_id}")

    mapping = SOURCE_MAPPINGS[source_id]

    quality = validate_historical_response(
        payload,
        list(mapping),
        start_date,
        end_date,
    )

    if not quality["quality_passed"]:
        raise DataQualityError(quality)

    hourly = payload["hourly"]

    timestamps = pd.to_datetime(
        hourly["time"],
        utc=True,
        format="ISO8601",
    )

    rows = []

    for index, timestamp in enumerate(timestamps):
        row = {
            "city_id": city_id,
            "source_id": source_id,
            "timestamp_utc": timestamp.to_pydatetime(),
            "grid_latitude": payload.get("latitude"),
            "grid_longitude": payload.get("longitude"),
            "raw_response_id": raw_response_id,
        }

        for api_name, column_name in mapping.items():
            value = float(hourly[api_name][index])

            if not math.isfinite(value):
                raise ValueError(f"Non-finite value: {api_name}")

            row[column_name] = value

        rows.append(row)

    return rows, quality
