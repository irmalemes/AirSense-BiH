"""Tests for forecasting model training and selection."""

import numpy as np
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline

from airsense.ml.features import (
    FEATURE_COLUMNS,
    NUMERIC_FEATURE_COLUMNS,
    TARGET_COLUMN,
)
from airsense.ml.training import (
    MODEL_NAMES,
    build_model,
    evaluate_predictions,
    fit_model,
    get_predictors,
    predict_candidate,
    predict_model,
    select_best_candidate,
)


def make_training_frame():
    rng = np.random.default_rng(42)

    frame = pd.DataFrame(
        {
            column: rng.uniform(
                1,
                100,
                size=100,
            )
            for column in NUMERIC_FEATURE_COLUMNS
        }
    )

    frame["city_id"] = ["sarajevo"] * 50 + ["tuzla"] * 50

    frame[TARGET_COLUMN] = frame["pm25"] * 0.8 + 5

    frame["baseline_persistence"] = frame["pm25"]

    frame["baseline_seasonal_naive"] = frame["pm25_lag_168h"]

    return frame


@pytest.mark.parametrize(
    "name",
    MODEL_NAMES,
)
def test_model_creation(name):
    assert isinstance(
        build_model(name),
        Pipeline,
    )


def test_unknown_model():
    with pytest.raises(ValueError):
        build_model("unknown")


def test_predictor_selection():
    frame = make_training_frame()

    predictors = get_predictors(frame)

    assert list(predictors.columns) == list(FEATURE_COLUMNS)

    assert TARGET_COLUMN not in predictors


def test_linear_model_training():
    frame = make_training_frame()

    model, elapsed = fit_model(
        "linear_regression",
        frame,
    )

    predictions = predict_model(
        model,
        frame,
    )

    assert len(predictions) == len(frame)
    assert np.isfinite(predictions).all()
    assert elapsed >= 0


def test_predictions_non_negative():
    frame = make_training_frame()

    frame[TARGET_COLUMN] = -10.0

    model, _ = fit_model(
        "linear_regression",
        frame,
    )

    predictions = predict_model(
        model,
        frame,
    )

    assert (predictions >= 0).all()


def test_unknown_city_inference():
    frame = make_training_frame()

    model, _ = fit_model(
        "linear_regression",
        frame,
    )

    inference = frame.iloc[:5].copy()

    inference["city_id"] = "mostar"

    predictions = predict_model(
        model,
        inference,
    )

    assert len(predictions) == 5
    assert np.isfinite(predictions).all()


def test_persistence_predictions():
    frame = make_training_frame()

    predictions = predict_candidate(
        "persistence",
        frame,
    )

    np.testing.assert_array_equal(
        predictions,
        frame["baseline_persistence"],
    )


def test_seasonal_predictions():
    frame = make_training_frame()

    predictions = predict_candidate(
        "seasonal_naive",
        frame,
    )

    np.testing.assert_array_equal(
        predictions,
        frame["baseline_seasonal_naive"],
    )


def test_missing_fitted_model():
    with pytest.raises(ValueError):
        predict_candidate(
            "xgboost",
            make_training_frame(),
        )


def test_city_level_metrics():
    frame = make_training_frame()

    metrics = evaluate_predictions(
        frame,
        frame[TARGET_COLUMN].to_numpy(),
    )

    assert metrics["mae"] == 0

    assert set(metrics["per_city"]) == {
        "sarajevo",
        "tuzla",
    }


def test_best_model_selection():
    results = {
        "linear_regression": {"mae": 12.0},
        "random_forest": {"mae": 10.0},
        "xgboost": {"mae": 8.0},
    }

    assert select_best_candidate(results) == "xgboost"


def test_baseline_can_win():
    results = {
        "persistence": {"mae": 5.0},
        "xgboost": {"mae": 8.0},
    }

    assert select_best_candidate(results) == "persistence"


def test_empty_model_selection():
    with pytest.raises(ValueError):
        select_best_candidate({})
