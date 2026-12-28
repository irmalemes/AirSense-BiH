"""Tests for chronological forecasting evaluation."""

import pandas as pd
import pytest

from airsense.ml.evaluation import (
    chronological_split,
    expanding_window_splits,
    mae_skill_score,
    regression_metrics,
)


def make_timeline():
    timestamps = pd.date_range(
        "2024-01-01",
        "2025-12-31 23:00",
        freq="h",
        tz="UTC",
    )

    return pd.DataFrame(
        {
            "timestamp_utc": timestamps,
            "target_timestamp_utc": (timestamps + pd.Timedelta(hours=24)),
        }
    )


def test_chronological_order():
    splits = chronological_split(make_timeline())

    assert splits["train"]["timestamp_utc"].max() < splits["validation"]["timestamp_utc"].min()

    assert splits["validation"]["timestamp_utc"].max() < splits["test"]["timestamp_utc"].min()


def test_no_overlapping_targets():
    splits = chronological_split(make_timeline())

    assert (
        splits["train"]["target_timestamp_utc"].max() < splits["validation"]["timestamp_utc"].min()
    )

    assert (
        splits["validation"]["target_timestamp_utc"].max() < splits["test"]["timestamp_utc"].min()
    )


def test_test_targets_within_period():
    splits = chronological_split(make_timeline())

    assert splits["test"]["target_timestamp_utc"].max() < pd.Timestamp("2026-01-01", tz="UTC")


def test_expanding_window():
    folds = list(expanding_window_splits(make_timeline()))

    assert len(folds) == 3

    sizes = [len(train) for _, train, _ in folds]

    assert sizes[0] < sizes[1] < sizes[2]


def test_backtesting_has_no_target_overlap():
    for _, train, validation in expanding_window_splits(make_timeline()):
        assert train["target_timestamp_utc"].max() < validation["timestamp_utc"].min()


def test_perfect_predictions():
    metrics = regression_metrics(
        [1, 2, 3],
        [1, 2, 3],
    )

    assert metrics["mae"] == 0
    assert metrics["rmse"] == 0
    assert metrics["r2"] == 1
    assert metrics["bias"] == 0


def test_known_prediction_error():
    metrics = regression_metrics(
        [1, 2, 3],
        [2, 3, 4],
    )

    assert metrics["mae"] == 1
    assert metrics["rmse"] == 1
    assert metrics["bias"] == 1


def test_constant_target():
    metrics = regression_metrics(
        [5, 5, 5],
        [4, 5, 6],
    )

    assert metrics["r2"] is None


def test_shape_mismatch():
    with pytest.raises(ValueError):
        regression_metrics(
            [1, 2, 3],
            [1, 2],
        )


def test_non_finite_prediction():
    with pytest.raises(ValueError):
        regression_metrics(
            [1, 2],
            [1, float("nan")],
        )


def test_positive_skill_score():
    assert mae_skill_score(8, 10) == pytest.approx(0.2)


def test_negative_skill_score():
    assert mae_skill_score(12, 10) == pytest.approx(-0.2)


def test_zero_baseline_error():
    assert mae_skill_score(1, 0) is None
