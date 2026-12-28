"""Tests for forecasting explanation utilities."""

import numpy as np
import pandas as pd
import pytest

from airsense.ml.explainability import (
    sample_rows,
    summarize_shap_values,
)


def test_sample_size_limit():
    frame = pd.DataFrame(
        {
            "value": range(100),
        }
    )

    result = sample_rows(frame, 20)

    assert len(result) == 20


def test_small_dataset_sampling():
    frame = pd.DataFrame(
        {
            "value": range(5),
        }
    )

    assert len(sample_rows(frame, 20)) == 5


def test_sampling_reproducibility():
    frame = pd.DataFrame(
        {
            "value": range(100),
        }
    )

    pd.testing.assert_frame_equal(
        sample_rows(frame, 20),
        sample_rows(frame, 20),
    )


def test_empty_sample_rejected():
    with pytest.raises(ValueError):
        sample_rows(pd.DataFrame(), 10)


def test_invalid_sample_size():
    with pytest.raises(ValueError):
        sample_rows(
            pd.DataFrame({"value": [1]}),
            0,
        )


def test_shap_importance_ranking():
    values = np.array(
        [
            [1.0, 5.0, 2.0],
            [-1.0, -5.0, 2.0],
        ]
    )

    result = summarize_shap_values(
        values,
        ["a", "b", "c"],
    )

    assert result["feature"].tolist() == [
        "b",
        "c",
        "a",
    ]


def test_mean_absolute_shap():
    values = np.array(
        [
            [2.0],
            [-4.0],
        ]
    )

    result = summarize_shap_values(
        values,
        ["pm25"],
    )

    assert result.loc[0, "mean_abs_shap"] == 3.0
    assert result.loc[0, "mean_shap"] == -1.0


def test_invalid_shap_dimensions():
    with pytest.raises(ValueError):
        summarize_shap_values(
            np.array([1.0, 2.0]),
            ["a", "b"],
        )


def test_shap_feature_count_mismatch():
    with pytest.raises(ValueError):
        summarize_shap_values(
            np.ones((3, 2)),
            ["a"],
        )


def test_non_finite_shap_rejected():
    with pytest.raises(ValueError):
        summarize_shap_values(
            np.array([[float("nan")]]),
            ["a"],
        )


def test_empty_shap_rejected():
    with pytest.raises(ValueError):
        summarize_shap_values(
            np.empty((0, 1)),
            ["a"],
        )
