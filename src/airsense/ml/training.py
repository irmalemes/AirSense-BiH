"""Train and evaluate PM2.5 forecasting models."""

import time

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor

from airsense.ml.evaluation import (
    mae_skill_score,
    regression_metrics,
)
from airsense.ml.features import (
    FEATURE_COLUMNS,
    NUMERIC_FEATURE_COLUMNS,
    TARGET_COLUMN,
)

RANDOM_STATE = 42
N_JOBS = 2

BASELINES = {
    "persistence": "baseline_persistence",
    "seasonal_naive": "baseline_seasonal_naive",
}

MODEL_NAMES = (
    "linear_regression",
    "random_forest",
    "xgboost",
)


def build_preprocessor(
    scale_numeric: bool = False,
) -> ColumnTransformer:
    """Build train-fitted numerical and categorical preprocessing."""
    numeric_transformer = StandardScaler() if scale_numeric else "passthrough"

    return ColumnTransformer(
        transformers=[
            (
                "numeric",
                numeric_transformer,
                list(NUMERIC_FEATURE_COLUMNS),
            ),
            (
                "city",
                OneHotEncoder(
                    handle_unknown="ignore",
                    sparse_output=False,
                ),
                ["city_id"],
            ),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )


def build_model(name: str) -> Pipeline:
    """Create a fresh reproducible forecasting pipeline."""
    if name == "linear_regression":
        estimator = LinearRegression()

    elif name == "random_forest":
        estimator = RandomForestRegressor(
            n_estimators=100,
            max_depth=14,
            min_samples_leaf=5,
            max_features=0.8,
            random_state=RANDOM_STATE,
            n_jobs=N_JOBS,
        )

    elif name == "xgboost":
        estimator = XGBRegressor(
            objective="reg:squarederror",
            n_estimators=300,
            max_depth=6,
            learning_rate=0.05,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_lambda=1.0,
            tree_method="hist",
            random_state=RANDOM_STATE,
            n_jobs=N_JOBS,
            verbosity=0,
        )

    else:
        raise ValueError(f"Unsupported model: {name}")

    return Pipeline(
        [
            (
                "preprocessor",
                build_preprocessor(scale_numeric=(name == "linear_regression")),
            ),
            ("model", estimator),
        ]
    )


def get_predictors(
    frame: pd.DataFrame,
) -> pd.DataFrame:
    """Select only approved forecasting predictors."""
    return frame.loc[:, list(FEATURE_COLUMNS)]


def fit_model(
    name: str,
    train: pd.DataFrame,
) -> tuple[Pipeline, float]:
    """Fit a fresh pipeline and record training duration."""
    model = build_model(name)

    started = time.perf_counter()

    model.fit(
        get_predictors(train),
        train[TARGET_COLUMN],
    )

    elapsed = time.perf_counter() - started

    return model, round(elapsed, 4)


def predict_model(
    model: Pipeline,
    frame: pd.DataFrame,
) -> np.ndarray:
    """Predict non-negative pollutant concentrations."""
    predictions = model.predict(get_predictors(frame))

    return np.clip(
        np.asarray(predictions, dtype=float),
        0,
        None,
    )


def predict_candidate(
    name: str,
    frame: pd.DataFrame,
    model: Pipeline | None = None,
) -> np.ndarray:
    """Generate predictions from a baseline or fitted model."""
    if name in BASELINES:
        return frame[BASELINES[name]].to_numpy(dtype=float)

    if model is None:
        raise ValueError(f"Fitted model required for {name}.")

    return predict_model(model, frame)


def evaluate_predictions(
    frame: pd.DataFrame,
    predictions: np.ndarray,
) -> dict:
    """Evaluate global and city-level forecasting performance."""
    predictions = np.asarray(
        predictions,
        dtype=float,
    )

    actual = frame[TARGET_COLUMN].to_numpy(dtype=float)

    metrics = regression_metrics(
        actual,
        predictions,
    )

    persistence = regression_metrics(
        actual,
        frame["baseline_persistence"],
    )

    seasonal = regression_metrics(
        actual,
        frame["baseline_seasonal_naive"],
    )

    metrics["skill_vs_persistence"] = mae_skill_score(
        metrics["mae"],
        persistence["mae"],
    )

    metrics["skill_vs_seasonal_naive"] = mae_skill_score(
        metrics["mae"],
        seasonal["mae"],
    )

    city_metrics = {}

    cities = frame["city_id"].to_numpy()

    for city_id in sorted(frame["city_id"].unique()):
        mask = cities == city_id

        if mask.sum() < 2:
            continue

        city_metrics[city_id] = regression_metrics(
            actual[mask],
            predictions[mask],
        )

    metrics["per_city"] = city_metrics

    return metrics


def select_best_candidate(
    results: dict,
) -> str:
    """Select a candidate using validation MAE only."""
    if not results:
        raise ValueError("No validation results available.")

    return min(
        results,
        key=lambda name: results[name]["mae"],
    )
