"""Extract validated historical data for machine learning."""

import pandas as pd
from sqlalchemy import text

from airsense.db.session import get_engine

DATASET_SQL = """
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
WHERE timestamp_utc >= :start_date
    AND timestamp_utc < :end_date
ORDER BY city_id, timestamp_utc
"""


def load_historical_dataset(
    start_date: str = "2024-01-01",
    end_date: str = "2026-01-01",
) -> pd.DataFrame:
    """Load an ordered dataset using an exclusive end date."""
    start = pd.to_datetime(start_date, utc=True)
    end = pd.to_datetime(end_date, utc=True)

    if end <= start:
        raise ValueError("Invalid dataset date range.")

    with get_engine().connect() as connection:
        frame = pd.read_sql_query(
            text(DATASET_SQL),
            connection,
            params={
                "start_date": start.to_pydatetime(),
                "end_date": end.to_pydatetime(),
            },
        )

    if frame.empty:
        raise ValueError("Historical dataset is empty.")

    frame["timestamp_utc"] = pd.to_datetime(
        frame["timestamp_utc"],
        utc=True,
    )

    if frame.duplicated(["city_id", "timestamp_utc"]).any():
        raise ValueError("Duplicate city-hour records.")

    return frame.sort_values(["city_id", "timestamp_utc"]).reset_index(drop=True)
