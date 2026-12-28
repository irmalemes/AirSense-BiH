"""Forecast inference using trusted trained model artifacts."""

from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from airsense.ml.features import (
    FEATURE_COLUMNS,
    FORECAST_HORIZON,
    build_features,
)
from airsense.ml.training import (
    BASELINES,
    MODEL_NAMES,
    predict_candidate,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

MODEL_PATH = PROJECT_ROOT / "artifacts" / "models" / "forecasting_model.joblib"


def validate_model_bundle(bundle: dict) -> None:
    """Validate the forecasting artifact contract."""
    required = {
        "model_name",
        "pipeline",
        "feature_columns",
        "forecast_horizon_hours",
    }

    missing = required.difference(bundle)

    if missing:
        raise ValueError(f"Missing model metadata: {sorted(missing)}")

    if bundle["model_name"] not in {
        *BASELINES,
        *MODEL_NAMES,
    }:
        raise ValueError("Unsupported forecasting model.")

    if tuple(bundle["feature_columns"]) != tuple(FEATURE_COLUMNS):
        raise ValueError("Model feature schema mismatch.")

    if bundle["forecast_horizon_hours"] != FORECAST_HORIZON:
        raise ValueError("Forecast horizon mismatch.")

    if bundle["model_name"] not in BASELINES and bundle["pipeline"] is None:
        raise ValueError("Missing fitted pipeline.")


@lru_cache(maxsize=1)
def load_model_bundle(
    path: Path = MODEL_PATH,
) -> dict:
    """Load and cache a trusted local model artifact."""
    if not path.exists():
        raise FileNotFoundError(
            "Forecasting model unavailable. Complete final model training first."
        )

    bundle = joblib.load(path)

    if not isinstance(bundle, dict):
        raise ValueError("Invalid model artifact.")

    validate_model_bundle(bundle)

    return bundle


def prepare_inference_row(
    history: pd.DataFrame,
    city_id: str,
) -> pd.DataFrame:
    """Build features for the latest available city hour."""
    city = history.loc[history["city_id"] == city_id].copy()

    if city.empty:
        raise ValueError(f"No historical data for city: {city_id}")

    city["timestamp_utc"] = pd.to_datetime(
        city["timestamp_utc"],
        utc=True,
    )

    latest_timestamp = city["timestamp_utc"].max()

    features = build_features(
        city,
        require_target=False,
    )

    if features.empty:
        raise ValueError("Insufficient historical feature coverage.")

    latest = features.loc[features["timestamp_utc"] == latest_timestamp]

    if len(latest) != 1:
        raise ValueError("Latest observation has incomplete features.")

    return latest.reset_index(drop=True)


def generate_forecast(
    history: pd.DataFrame,
    city_id: str,
    bundle: dict | None = None,
) -> dict:
    """Predict modelled PM2.5 at a 24-hour horizon."""
    if bundle is None:
        bundle = load_model_bundle()

    validate_model_bundle(bundle)

    row = prepare_inference_row(
        history,
        city_id,
    )

    model_name = bundle["model_name"]

    prediction = float(
        predict_candidate(
            model_name,
            row,
            bundle["pipeline"],
        )[0]
    )

    if not np.isfinite(prediction):
        raise ValueError("Non-finite model prediction.")

    origin = row.iloc[0]["timestamp_utc"]

    target = origin + pd.Timedelta(hours=FORECAST_HORIZON)

    return {
        "city_id": city_id,
        "model_name": model_name,
        "origin_timestamp_utc": origin.isoformat(),
        "target_timestamp_utc": target.isoformat(),
        "forecast_horizon_hours": FORECAST_HORIZON,
        "predicted_pm25": round(prediction, 4),
        "current_pm25": float(row.iloc[0]["pm25"]),
        "persistence_baseline": float(row.iloc[0]["baseline_persistence"]),
        "seasonal_naive_baseline": float(row.iloc[0]["baseline_seasonal_naive"]),
        "unit": "µg/m³",
        "target_data_type": "modelled",
        "target_provider": "CAMS",
        "forecast_type": "historical_origin",
        "is_live_forecast": False,
    }
