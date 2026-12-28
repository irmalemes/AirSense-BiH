"""SHAP explanations for fitted forecasting pipelines."""

import numpy as np
import pandas as pd
import shap
from sklearn.pipeline import Pipeline

from airsense.ml.training import get_predictors

RANDOM_STATE = 42
EXPLANATION_SAMPLE_SIZE = 300
BACKGROUND_SAMPLE_SIZE = 100


def sample_rows(
    frame: pd.DataFrame,
    max_rows: int,
) -> pd.DataFrame:
    """Select a reproducible bounded sample."""
    if max_rows < 1:
        raise ValueError("Sample size must be positive.")

    if frame.empty:
        raise ValueError("Cannot sample an empty dataset.")

    return frame.sample(
        n=min(len(frame), max_rows),
        random_state=RANDOM_STATE,
    ).reset_index(drop=True)


def summarize_shap_values(
    values: np.ndarray,
    feature_names: list[str],
) -> pd.DataFrame:
    """Rank features by mean absolute SHAP contribution."""
    values = np.asarray(values, dtype=float)

    if values.ndim != 2:
        raise ValueError("Expected two-dimensional SHAP values.")

    if values.shape[0] == 0:
        raise ValueError("Empty SHAP values.")

    if values.shape[1] != len(feature_names):
        raise ValueError("Feature count mismatch.")

    if not np.isfinite(values).all():
        raise ValueError("Non-finite SHAP values.")

    result = pd.DataFrame(
        {
            "feature": feature_names,
            "mean_abs_shap": np.abs(values).mean(axis=0),
            "mean_shap": values.mean(axis=0),
        }
    )

    return result.sort_values(
        "mean_abs_shap",
        ascending=False,
    ).reset_index(drop=True)


def explain_pipeline(
    pipeline: Pipeline,
    model_name: str,
    background: pd.DataFrame,
    evaluation: pd.DataFrame,
) -> tuple[pd.DataFrame, shap.Explanation]:
    """Explain raw model outputs using fitted preprocessing."""
    background_sample = sample_rows(
        background,
        BACKGROUND_SAMPLE_SIZE,
    )

    evaluation_sample = sample_rows(
        evaluation,
        EXPLANATION_SAMPLE_SIZE,
    )

    preprocessor = pipeline.named_steps["preprocessor"]

    estimator = pipeline.named_steps["model"]

    background_values = preprocessor.transform(get_predictors(background_sample))

    evaluation_values = preprocessor.transform(get_predictors(evaluation_sample))

    feature_names = preprocessor.get_feature_names_out().tolist()

    if model_name in {
        "random_forest",
        "xgboost",
    }:
        explainer = shap.TreeExplainer(
            estimator,
            data=background_values,
            feature_perturbation="interventional",
        )

    elif model_name == "linear_regression":
        explainer = shap.LinearExplainer(
            estimator,
            background_values,
        )

    else:
        raise ValueError(f"Unsupported explanation model: {model_name}")

    explanation = explainer(evaluation_values)

    explanation.feature_names = feature_names

    importance = summarize_shap_values(
        explanation.values,
        feature_names,
    )

    return importance, explanation
