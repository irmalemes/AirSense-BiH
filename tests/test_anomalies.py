"""Tests for historical pollution anomaly detection."""

import numpy as np
import pandas as pd
import pytest

from airsense.ml.anomalies import (
    detect_city_anomalies,
    detect_statistical_anomalies,
    fit_isolation_forest,
    score_isolation_forest,
    summarize_anomalies,
)
from airsense.ml.features import RAW_FEATURE_COLUMNS


def make_data(
    hours=400,
    city_id="sarajevo",
):
    rng = np.random.default_rng(42)

    frame = pd.DataFrame(
        {
            "city_id": city_id,
            "timestamp_utc": pd.date_range(
                "2024-01-01",
                periods=hours,
                freq="h",
                tz="UTC",
            ),
        }
    )

    for column in RAW_FEATURE_COLUMNS:
        frame[column] = rng.uniform(
            10,
            20,
            size=hours,
        )

    return frame


def test_extreme_pm25_detected():
    frame = make_data()

    frame.loc[200, "pm25"] = 500

    result = detect_statistical_anomalies(frame)

    assert bool(result.loc[200, "statistical_anomaly"])


def test_warmup_not_evaluable():
    result = detect_statistical_anomalies(make_data())

    assert not result.iloc[:168]["statistical_evaluable"].any()


def test_current_value_excluded_from_history():
    frame = make_data()

    original = detect_statistical_anomalies(frame)

    frame.loc[200, "pm25"] = 10000

    modified = detect_statistical_anomalies(frame)

    assert original.loc[200, "rolling_mean"] == pytest.approx(modified.loc[200, "rolling_mean"])

    assert original.loc[200, "rolling_std"] == pytest.approx(modified.loc[200, "rolling_std"])


def test_future_values_do_not_change_past():
    frame = make_data()

    original = detect_statistical_anomalies(frame)

    frame.loc[250:, "pm25"] = 10000

    modified = detect_statistical_anomalies(frame)

    pd.testing.assert_series_equal(
        original.loc[:249, "z_score"],
        modified.loc[:249, "z_score"],
    )


def test_zero_variance_is_not_evaluable():
    frame = make_data()

    frame["pm25"] = 10.0

    result = detect_statistical_anomalies(frame)

    assert not result["statistical_evaluable"].any()


def test_city_isolation():
    raw = pd.concat(
        [
            make_data(city_id="sarajevo"),
            make_data(city_id="tuzla"),
        ]
    )

    result = detect_statistical_anomalies(raw)

    for _, city in result.groupby("city_id"):
        assert not city.iloc[:168]["statistical_evaluable"].any()


def test_missing_hour_invalidates_window():
    frame = make_data()

    frame = frame.drop(index=190)

    result = detect_statistical_anomalies(frame)

    timestamp = pd.Timestamp(
        "2024-01-09 08:00",
        tz="UTC",
    )

    row = result.loc[result["timestamp_utc"] == timestamp]

    assert len(row) == 1

    assert not bool(row.iloc[0]["statistical_evaluable"])


def test_invalid_window():
    with pytest.raises(ValueError):
        detect_statistical_anomalies(
            make_data(),
            window=1,
        )


def test_invalid_threshold():
    with pytest.raises(ValueError):
        detect_statistical_anomalies(
            make_data(),
            threshold=0,
        )


def test_duplicate_timestamp_rejected():
    frame = make_data()

    frame = pd.concat(
        [
            frame,
            frame.iloc[[0]],
        ]
    )

    with pytest.raises(ValueError):
        detect_statistical_anomalies(frame)


def test_isolation_forest_scoring():
    frame = make_data()

    model = fit_isolation_forest(frame.iloc[:300])

    result = score_isolation_forest(
        model,
        frame.iloc[300:],
    )

    assert len(result) == 100

    assert np.isfinite(result["isolation_score"]).all()


def test_invalid_contamination():
    with pytest.raises(ValueError):
        fit_isolation_forest(
            make_data(),
            contamination=0,
        )


def test_insufficient_reference_data():
    with pytest.raises(ValueError):
        fit_isolation_forest(make_data(hours=5))


def test_reference_period_excluded():
    frame = make_data()

    result, models = detect_city_anomalies(
        frame,
        reference_end="2024-01-10",
    )

    assert result["timestamp_utc"].min() >= pd.Timestamp(
        "2024-01-10",
        tz="UTC",
    )

    assert "sarajevo" in models


def test_combined_anomaly_logic():
    result, _ = detect_city_anomalies(
        make_data(),
        reference_end="2024-01-10",
    )

    expected = result["statistical_anomaly"] | result["isolation_anomaly"]

    pd.testing.assert_series_equal(
        result["combined_anomaly"],
        expected,
        check_names=False,
    )


def test_anomaly_summary():
    result, _ = detect_city_anomalies(
        make_data(),
        reference_end="2024-01-10",
    )

    summary = summarize_anomalies(result)

    assert summary["records"] == len(result)

    assert summary["combined_anomalies"] >= summary["agreement_anomalies"]

    assert 0 <= summary["combined_anomaly_rate_pct"] <= 100
