"""Tests for frontend environmental analytics."""

from datetime import date

import pandas as pd
import pytest
from frontend.analytics_utils import (
    comparison_metrics,
    complete_periods,
    monthly_climatology,
    prepare_time_series,
    records_frame,
    validate_date_range,
    weighted_mean,
)


def test_records_frame_dictionary():
    frame = records_frame({"records": [{"pm25": 20.0}]})
    assert len(frame) == 1
    assert frame.iloc[0]["pm25"] == 20.0


def test_records_frame_list():
    assert len(records_frame([{"city_id": "vitez"}])) == 1


def test_empty_records():
    assert records_frame({"records": []}).empty


def test_invalid_collection():
    with pytest.raises(ValueError):
        records_frame("invalid")


def test_time_series_sorting():
    frame = pd.DataFrame(
        {
            "date_utc": [
                "2025-01-02",
                "2025-01-01",
            ],
            "pm25": [20, 10],
        }
    )

    result = prepare_time_series(
        frame,
        "date_utc",
    )

    assert result.iloc[0]["pm25"] == 10
    assert str(result["date_utc"].dt.tz) == "UTC"


def test_missing_time_column():
    with pytest.raises(ValueError):
        prepare_time_series(
            pd.DataFrame({"pm25": [20]}),
            "date_utc",
        )


def test_valid_date_range():
    assert validate_date_range(
        date(2024, 1, 1),
        date(2025, 12, 31),
    )


def test_reversed_date_range():
    assert not validate_date_range(
        date(2025, 1, 1),
        date(2024, 1, 1),
    )


def test_date_outside_historical_period():
    assert not validate_date_range(
        date(2023, 1, 1),
        date(2025, 1, 1),
    )


def test_complete_period_filter():
    frame = pd.DataFrame(
        {
            "is_complete": [True, False],
            "pm25_mean": [10, 20],
        }
    )

    result = complete_periods(frame)

    assert len(result) == 1
    assert result.iloc[0]["pm25_mean"] == 10


def test_weighted_mean():
    frame = pd.DataFrame(
        {
            "pm25_mean": [10, 30],
            "available_hours": [24, 72],
        }
    )

    assert (
        weighted_mean(
            frame,
            "pm25_mean",
        )
        == 25.0
    )


def test_weighted_mean_empty():
    assert (
        weighted_mean(
            pd.DataFrame(),
            "pm25_mean",
        )
        is None
    )


def test_weighted_mean_zero_weights():
    frame = pd.DataFrame(
        {
            "pm25_mean": [10],
            "available_hours": [0],
        }
    )

    assert (
        weighted_mean(
            frame,
            "pm25_mean",
        )
        is None
    )


def test_weighted_mean_missing_values():
    frame = pd.DataFrame(
        {
            "pm25_mean": [10, None],
            "available_hours": [24, 24],
        }
    )

    assert (
        weighted_mean(
            frame,
            "pm25_mean",
        )
        == 10.0
    )


def test_monthly_climatology():
    frame = pd.DataFrame(
        {
            "month_utc": [
                "2024-01-01",
                "2025-01-01",
                "2025-02-01",
            ],
            "pm25_mean": [10, 30, 15],
            "available_hours": [744, 744, 672],
        }
    )

    result = monthly_climatology(
        frame,
        "pm25_mean",
    )

    assert len(result) == 2
    assert result.iloc[0]["mean"] == 20.0
    assert result.iloc[1]["mean"] == 15.0


def test_comparison_metrics():
    frame = pd.DataFrame(
        {
            "modelled_pm25": [12, 18, 30],
            "observed_pm25": [10, 20, 30],
        }
    )

    metrics = comparison_metrics(frame)

    assert metrics["matched_hours"] == 3
    assert metrics["mae"] == pytest.approx(4 / 3)
    assert metrics["rmse"] == pytest.approx((8 / 3) ** 0.5)
    assert metrics["bias"] == 0.0


def test_empty_comparison():
    assert comparison_metrics(pd.DataFrame()) == {"matched_hours": 0}


def test_constant_comparison_correlation():
    frame = pd.DataFrame(
        {
            "modelled_pm25": [10, 10],
            "observed_pm25": [15, 20],
        }
    )

    assert comparison_metrics(frame)["pearson"] is None
