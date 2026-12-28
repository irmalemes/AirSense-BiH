"""Shared utilities for environmental analytics."""

from datetime import date

import pandas as pd

HISTORICAL_START = date(2024, 1, 1)
HISTORICAL_END = date(2025, 12, 31)

POLLUTANTS = {
    "PM2.5": "pm25",
    "PM10": "pm10",
    "Nitrogen dioxide (NO₂)": "no2",
    "Sulphur dioxide (SO₂)": "so2",
    "Carbon monoxide (CO)": "co",
    "Ozone (O₃)": "o3",
}

WEATHER_VARIABLES = {
    "Temperature": ("temperature", "°C"),
    "Relative humidity": ("humidity", "%"),
    "Wind speed": ("wind_speed", "km/h"),
    "Surface pressure": ("pressure", "hPa"),
}


def records_frame(payload: dict | list) -> pd.DataFrame:
    """Convert an API collection into a DataFrame."""
    if isinstance(payload, list):
        return pd.DataFrame(payload)

    if isinstance(payload, dict):
        return pd.DataFrame(payload.get("records", []))

    raise ValueError("Unsupported API collection.")


def prepare_time_series(
    frame: pd.DataFrame,
    time_column: str,
) -> pd.DataFrame:
    """Normalize timestamps and sort records."""
    result = frame.copy()

    if result.empty:
        return result

    if time_column not in result.columns:
        raise ValueError("Missing time column.")

    result[time_column] = pd.to_datetime(
        result[time_column],
        utc=True,
        errors="raise",
    )

    return result.sort_values(time_column).reset_index(drop=True)


def validate_date_range(
    start_date: date,
    end_date: date,
) -> bool:
    """Validate a historical analysis period."""
    return HISTORICAL_START <= start_date <= end_date <= HISTORICAL_END


def complete_periods(
    frame: pd.DataFrame,
) -> pd.DataFrame:
    """Exclude incomplete aggregation periods."""
    if "is_complete" not in frame.columns:
        return frame.copy()

    return frame.loc[frame["is_complete"].eq(True)].copy()


def weighted_mean(
    frame: pd.DataFrame,
    value_column: str,
    weight_column: str = "available_hours",
) -> float | None:
    """Calculate a coverage-weighted mean."""
    if frame.empty:
        return None

    valid = frame[[value_column, weight_column]].dropna()

    valid = valid.loc[valid[weight_column] > 0]

    total_weight = valid[weight_column].sum()

    if total_weight <= 0:
        return None

    return float((valid[value_column] * valid[weight_column]).sum() / total_weight)


def monthly_climatology(
    frame: pd.DataFrame,
    value_column: str,
) -> pd.DataFrame:
    """Calculate weighted calendar-month averages."""
    if frame.empty:
        return pd.DataFrame(columns=["month", "mean"])

    result = prepare_time_series(
        frame,
        "month_utc",
    )

    result["month"] = result["month_utc"].dt.month

    rows = []

    for month, group in result.groupby("month"):
        rows.append(
            {
                "month": int(month),
                "mean": weighted_mean(
                    group,
                    value_column,
                ),
            }
        )

    return pd.DataFrame(rows)


def comparison_metrics(
    frame: pd.DataFrame,
) -> dict:
    """Calculate modelled-observed agreement metrics."""
    if frame.empty:
        return {"matched_hours": 0}

    valid = frame[["modelled_pm25", "observed_pm25"]].dropna()

    if valid.empty:
        return {"matched_hours": 0}

    errors = valid["modelled_pm25"] - valid["observed_pm25"]

    correlation = None

    if (
        len(valid) >= 2
        and valid["modelled_pm25"].nunique() > 1
        and valid["observed_pm25"].nunique() > 1
    ):
        correlation = float(valid["modelled_pm25"].corr(valid["observed_pm25"]))

    return {
        "matched_hours": len(valid),
        "mae": float(errors.abs().mean()),
        "rmse": float(errors.pow(2).mean() ** 0.5),
        "bias": float(errors.mean()),
        "pearson": correlation,
    }
