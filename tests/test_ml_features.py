"""Tests for temporal feature correctness."""

import numpy as np
import pandas as pd
import pytest

from airsense.ml.features import (
    FEATURE_COLUMNS,
    RAW_FEATURE_COLUMNS,
    TARGET_COLUMN,
    build_features,
    encode_cyclical,
)


def make_city(
    city_id="sarajevo",
    hours=300,
    offset=0,
):
    timestamps = pd.date_range(
        "2024-01-01",
        periods=hours,
        freq="h",
        tz="UTC",
    )

    values = (
        np.arange(
            hours,
            dtype=float,
        )
        + offset
    )

    frame = pd.DataFrame(
        {
            "city_id": city_id,
            "timestamp_utc": timestamps,
        }
    )

    for column in RAW_FEATURE_COLUMNS:
        frame[column] = values

    return frame


def test_feature_columns_exist():
    result = build_features(make_city())

    assert set(FEATURE_COLUMNS).issubset(result.columns)


def test_target_horizon():
    result = build_features(make_city())

    assert (result[TARGET_COLUMN] == result["pm25"] + 24).all()


def test_target_timestamp():
    result = build_features(make_city())

    assert (
        result["target_timestamp_utc"] - result["timestamp_utc"] == pd.Timedelta(hours=24)
    ).all()


@pytest.mark.parametrize(
    "lag",
    [1, 3, 6, 12, 24, 48, 168],
)
def test_lag_values(lag):
    result = build_features(make_city())

    assert (result[f"pm25_lag_{lag}h"] == result["pm25"] - lag).all()


def test_rolling_mean():
    result = build_features(make_city())

    np.testing.assert_allclose(
        result["pm25_rolling_mean_24h"],
        result["pm25"] - 11.5,
    )


def test_persistence_baseline():
    result = build_features(make_city())

    assert (result["baseline_persistence"] == result["pm25"]).all()


def test_seasonal_baseline():
    result = build_features(make_city())

    assert (result["baseline_seasonal_naive"] == result["pm25"] - 144).all()


def test_city_isolation():
    raw = pd.concat(
        [
            make_city("sarajevo"),
            make_city("tuzla", offset=1000),
        ]
    )

    result = build_features(raw)

    for _, city in result.groupby("city_id"):
        assert (city["pm25_lag_24h"] == city["pm25"] - 24).all()


def test_missing_hour_does_not_shift_target():
    raw = make_city(hours=500)

    raw = raw.drop(index=250)

    result = build_features(raw)

    assert (result[TARGET_COLUMN] == result["pm25"] + 24).all()


def test_duplicate_city_hour_rejected():
    raw = make_city()

    raw = pd.concat(
        [
            raw,
            raw.iloc[[0]],
        ]
    )

    with pytest.raises(ValueError):
        build_features(raw)


def test_inference_keeps_latest_hour():
    raw = make_city()

    result = build_features(
        raw,
        require_target=False,
    )

    assert result["timestamp_utc"].max() == raw["timestamp_utc"].max()


def test_future_values_do_not_change_features():
    raw = make_city()

    cutoff = raw.loc[200, "timestamp_utc"]

    changed = raw.copy()

    changed.loc[
        changed["timestamp_utc"] > cutoff,
        "pm25",
    ] += 10000

    original = build_features(raw)
    modified = build_features(changed)

    original_row = original.loc[
        original["timestamp_utc"] == cutoff,
        list(FEATURE_COLUMNS),
    ].reset_index(drop=True)

    modified_row = modified.loc[
        modified["timestamp_utc"] == cutoff,
        list(FEATURE_COLUMNS),
    ].reset_index(drop=True)

    assert len(original_row) == 1
    assert len(modified_row) == 1

    pd.testing.assert_frame_equal(
        original_row,
        modified_row,
    )


def test_target_excluded_from_predictors():
    assert TARGET_COLUMN not in FEATURE_COLUMNS
    assert "target_timestamp_utc" not in FEATURE_COLUMNS


def test_cyclical_boundary():
    sine, cosine = encode_cyclical(
        np.array([0, 24]),
        24,
    )

    np.testing.assert_allclose(
        sine[0],
        sine[1],
        atol=1e-12,
    )

    np.testing.assert_allclose(
        cosine[0],
        cosine[1],
        atol=1e-12,
    )
