"""Chronological splitting and forecasting evaluation."""

import numpy as np
import pandas as pd
from sklearn.metrics import (
    mean_absolute_error,
    r2_score,
    root_mean_squared_error,
)

TRAIN_END = "2025-01-01"
VALIDATION_END = "2025-07-01"
TEST_END = "2026-01-01"


def chronological_split(
    frame: pd.DataFrame,
    train_end: str = TRAIN_END,
    validation_end: str = VALIDATION_END,
    test_end: str = TEST_END,
) -> dict[str, pd.DataFrame]:
    """Split data while purging overlapping forecast targets."""
    train_cutoff = pd.Timestamp(train_end, tz="UTC")
    validation_cutoff = pd.Timestamp(
        validation_end,
        tz="UTC",
    )
    test_cutoff = pd.Timestamp(test_end, tz="UTC")

    if not (train_cutoff < validation_cutoff < test_cutoff):
        raise ValueError("Invalid chronological boundaries.")

    origin = pd.to_datetime(
        frame["timestamp_utc"],
        utc=True,
    )

    target = pd.to_datetime(
        frame["target_timestamp_utc"],
        utc=True,
    )

    train = frame.loc[(origin < train_cutoff) & (target < train_cutoff)].copy()

    validation = frame.loc[
        (origin >= train_cutoff) & (origin < validation_cutoff) & (target < validation_cutoff)
    ].copy()

    test = frame.loc[
        (origin >= validation_cutoff) & (origin < test_cutoff) & (target < test_cutoff)
    ].copy()

    splits = {
        "train": train,
        "validation": validation,
        "test": test,
    }

    for name, split in splits.items():
        if split.empty:
            raise ValueError(f"Empty chronological split: {name}")

    return splits


def expanding_window_splits(
    frame: pd.DataFrame,
):
    """Yield three expanding-window development folds."""
    boundaries = (
        ("2024-07-01", "2024-10-01"),
        ("2024-10-01", "2025-01-01"),
        ("2025-01-01", "2025-04-01"),
    )

    origin = pd.to_datetime(
        frame["timestamp_utc"],
        utc=True,
    )

    target = pd.to_datetime(
        frame["target_timestamp_utc"],
        utc=True,
    )

    for fold, (start, end) in enumerate(
        boundaries,
        start=1,
    ):
        start_ts = pd.Timestamp(start, tz="UTC")
        end_ts = pd.Timestamp(end, tz="UTC")

        train = frame.loc[(origin < start_ts) & (target < start_ts)].copy()

        validation = frame.loc[(origin >= start_ts) & (origin < end_ts) & (target < end_ts)].copy()

        if train.empty or validation.empty:
            raise ValueError(f"Insufficient data for fold {fold}.")

        yield fold, train, validation


def regression_metrics(
    actual,
    predicted,
) -> dict:
    """Calculate comparable regression metrics."""
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)

    if actual.shape != predicted.shape:
        raise ValueError("Prediction shape mismatch.")

    if actual.ndim != 1 or len(actual) < 2:
        raise ValueError("At least two one-dimensional observations required.")

    if not (np.isfinite(actual).all() and np.isfinite(predicted).all()):
        raise ValueError("Non-finite evaluation values.")

    r2 = float(r2_score(actual, predicted)) if np.var(actual) > 0 else None

    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(root_mean_squared_error(actual, predicted)),
        "r2": r2,
        "bias": float(np.mean(predicted - actual)),
        "samples": int(len(actual)),
    }


def mae_skill_score(
    model_mae: float,
    baseline_mae: float,
) -> float | None:
    """Measure relative MAE improvement over a baseline."""
    if baseline_mae <= 0:
        return None

    return 1 - model_mae / baseline_mae
