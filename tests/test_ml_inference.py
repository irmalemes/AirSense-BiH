"""Tests for the forecasting inference service."""

import numpy as np
import pandas as pd
import pytest

from airsense.ml.features import (
    FEATURE_COLUMNS,
    RAW_FEATURE_COLUMNS,
)
from airsense.ml.inference import (
    generate_forecast,
    load_model_bundle,
    prepare_inference_row,
    validate_model_bundle,
)


@pytest.fixture
def history():
    rng = np.random.default_rng(42)

    frame = pd.DataFrame(
        {
            "city_id": "sarajevo",
            "timestamp_utc": pd.date_range(
                "2025-01-01",
                periods=240,
                freq="h",
                tz="UTC",
            ),
        }
    )

    for column in RAW_FEATURE_COLUMNS:
        frame[column] = rng.uniform(
            10,
            50,
            size=len(frame),
        )

    return frame


@pytest.fixture
def bundle():
    return {
        "model_name": "persistence",
        "pipeline": None,
        "feature_columns": list(FEATURE_COLUMNS),
        "forecast_horizon_hours": 24,
    }


def test_valid_model_bundle(bundle):
    validate_model_bundle(bundle)


def test_missing_metadata(bundle):
    del bundle["model_name"]

    with pytest.raises(ValueError):
        validate_model_bundle(bundle)


def test_invalid_model_name(bundle):
    bundle["model_name"] = "unknown"

    with pytest.raises(ValueError):
        validate_model_bundle(bundle)


def test_invalid_feature_schema(bundle):
    bundle["feature_columns"] = ["pm25"]

    with pytest.raises(ValueError):
        validate_model_bundle(bundle)


def test_invalid_forecast_horizon(bundle):
    bundle["forecast_horizon_hours"] = 12

    with pytest.raises(ValueError):
        validate_model_bundle(bundle)


def test_missing_fitted_pipeline(bundle):
    bundle["model_name"] = "random_forest"

    with pytest.raises(ValueError):
        validate_model_bundle(bundle)


def test_missing_model_artifact(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_model_bundle(tmp_path / "missing.joblib")


def test_latest_inference_row(history):
    row = prepare_inference_row(
        history,
        "sarajevo",
    )

    assert len(row) == 1

    assert row.iloc[0]["timestamp_utc"] == (history["timestamp_utc"].max())


def test_unknown_city(history):
    with pytest.raises(ValueError):
        prepare_inference_row(
            history,
            "unknown",
        )


def test_insufficient_history(history):
    with pytest.raises(ValueError):
        prepare_inference_row(
            history.iloc[:24],
            "sarajevo",
        )


def test_missing_latest_feature(history):
    history.loc[
        history.index[-1],
        "pm25",
    ] = np.nan

    with pytest.raises(ValueError):
        prepare_inference_row(
            history,
            "sarajevo",
        )


def test_persistence_prediction(history, bundle):
    result = generate_forecast(
        history,
        "sarajevo",
        bundle,
    )

    expected = history.iloc[-1]["pm25"]

    assert result["predicted_pm25"] == pytest.approx(
        expected,
        abs=0.0001,
    )


def test_forecast_timestamp(history, bundle):
    result = generate_forecast(
        history,
        "sarajevo",
        bundle,
    )

    origin = pd.Timestamp(result["origin_timestamp_utc"])

    target = pd.Timestamp(result["target_timestamp_utc"])

    assert target - origin == pd.Timedelta(hours=24)


def test_forecast_metadata(history, bundle):
    result = generate_forecast(
        history,
        "sarajevo",
        bundle,
    )

    assert result["target_data_type"] == "modelled"
    assert result["target_provider"] == "CAMS"
    assert result["is_live_forecast"] is False


def test_seasonal_naive_prediction(history, bundle):
    bundle["model_name"] = "seasonal_naive"

    result = generate_forecast(
        history,
        "sarajevo",
        bundle,
    )

    expected = history.iloc[-145]["pm25"]

    assert result["predicted_pm25"] == pytest.approx(
        expected,
        abs=0.0001,
    )
