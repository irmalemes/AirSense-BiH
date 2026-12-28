"""Leakage-aware feature engineering for PM2.5 forecasting."""

import numpy as np
import pandas as pd

FORECAST_HORIZON = 24

POLLUTANT_COLUMNS = (
    "pm25",
    "pm10",
    "no2",
    "so2",
    "co",
    "o3",
)

WEATHER_COLUMNS = (
    "temperature",
    "relative_humidity",
    "wind_speed",
    "wind_direction",
    "precipitation",
    "surface_pressure",
)

RAW_FEATURE_COLUMNS = (
    *POLLUTANT_COLUMNS,
    *WEATHER_COLUMNS,
)

PM25_LAGS = (1, 3, 6, 12, 24, 48, 168)
OTHER_POLLUTANT_LAGS = (1, 24)
ROLLING_WINDOWS = (3, 6, 12, 24, 168)

TARGET_COLUMN = "target_pm25_24h"

BASELINE_COLUMNS = (
    "baseline_persistence",
    "baseline_seasonal_naive",
)

TEMPORAL_COLUMNS = (
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "month_sin",
    "month_cos",
    "wind_direction_sin",
    "wind_direction_cos",
)

NUMERIC_FEATURE_COLUMNS = (
    *(column for column in RAW_FEATURE_COLUMNS if column != "wind_direction"),
    *(f"pm25_lag_{lag}h" for lag in PM25_LAGS),
    *(
        f"{column}_lag_{lag}h"
        for column in POLLUTANT_COLUMNS
        if column != "pm25"
        for lag in OTHER_POLLUTANT_LAGS
    ),
    *(f"pm25_rolling_mean_{window}h" for window in ROLLING_WINDOWS),
    *(f"pm25_rolling_std_{window}h" for window in ROLLING_WINDOWS),
    *TEMPORAL_COLUMNS,
)

FEATURE_COLUMNS = (
    "city_id",
    *NUMERIC_FEATURE_COLUMNS,
)


def validate_input(frame: pd.DataFrame) -> None:
    """Validate required columns and city-hour uniqueness."""
    required = {
        "city_id",
        "timestamp_utc",
        *RAW_FEATURE_COLUMNS,
    }

    missing = required.difference(frame.columns)

    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    if frame.empty:
        raise ValueError("Feature input is empty.")

    if frame["city_id"].isna().any():
        raise ValueError("Missing city identifiers.")

    if frame["timestamp_utc"].isna().any():
        raise ValueError("Missing timestamps.")

    if frame.duplicated(["city_id", "timestamp_utc"]).any():
        raise ValueError("Duplicate city-hour records.")


def encode_cyclical(
    values,
    period: int,
):
    """Encode periodic variables without boundary discontinuities."""
    angles = 2 * np.pi * values / period

    return np.sin(angles), np.cos(angles)


def build_city_features(
    frame: pd.DataFrame,
    city_id: str,
) -> pd.DataFrame:
    """Build features over an explicit hourly UTC time axis."""
    city = frame.sort_values("timestamp_utc").set_index("timestamp_utc")

    city = city.asfreq("h")

    city["city_id"] = city_id

    for lag in PM25_LAGS:
        city[f"pm25_lag_{lag}h"] = city["pm25"].shift(lag)

    for column in POLLUTANT_COLUMNS:
        if column == "pm25":
            continue

        for lag in OTHER_POLLUTANT_LAGS:
            city[f"{column}_lag_{lag}h"] = city[column].shift(lag)

    for window in ROLLING_WINDOWS:
        rolling = city["pm25"].rolling(
            window=window,
            min_periods=window,
        )

        city[f"pm25_rolling_mean_{window}h"] = rolling.mean()

        city[f"pm25_rolling_std_{window}h"] = rolling.std(ddof=0)

    city["hour_sin"], city["hour_cos"] = encode_cyclical(city.index.hour, 24)

    city["weekday_sin"], city["weekday_cos"] = encode_cyclical(city.index.dayofweek, 7)

    city["month_sin"], city["month_cos"] = encode_cyclical(city.index.month - 1, 12)

    (
        city["wind_direction_sin"],
        city["wind_direction_cos"],
    ) = encode_cyclical(
        city["wind_direction"],
        360,
    )

    city[TARGET_COLUMN] = city["pm25"].shift(-FORECAST_HORIZON)

    city["target_timestamp_utc"] = city.index + pd.Timedelta(hours=FORECAST_HORIZON)

    city["baseline_persistence"] = city["pm25"]

    city["baseline_seasonal_naive"] = city["pm25"].shift(168 - FORECAST_HORIZON)

    return city.reset_index()


def build_features(
    frame: pd.DataFrame,
    require_target: bool = True,
) -> pd.DataFrame:
    """Construct city-isolated forecasting features."""
    data = frame.copy()

    data["timestamp_utc"] = pd.to_datetime(
        data["timestamp_utc"],
        utc=True,
    )

    validate_input(data)

    if not (data["timestamp_utc"] == data["timestamp_utc"].dt.floor("h")).all():
        raise ValueError("Timestamps must align to UTC hours.")

    parts = []

    for city_id, city in data.groupby(
        "city_id",
        sort=True,
    ):
        parts.append(build_city_features(city, city_id))

    result = pd.concat(
        parts,
        ignore_index=True,
    )

    required = [
        *FEATURE_COLUMNS,
        *BASELINE_COLUMNS,
    ]

    if require_target:
        required.append(TARGET_COLUMN)

    result = result.replace(
        [np.inf, -np.inf],
        np.nan,
    )

    result = result.dropna(subset=required)

    return result.sort_values(["timestamp_utc", "city_id"]).reset_index(drop=True)
