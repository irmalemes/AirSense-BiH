"""Core tests for observed measurements and comparison metrics."""

from copy import deepcopy

import pandas as pd
import pytest
from scripts.compare_modelled_observed import calculate_metrics
from scripts.probe_openaq_historical import (
    build_expected_timestamps,
    build_request_params,
    validate_measurements,
)

CONFIG = {
    "parameter_id": 2,
    "parameter_name": "pm25",
    "expected_unit": "µg/m³",
}


@pytest.fixture
def record():
    return {
        "value": 20.0,
        "parameter": {
            "id": 2,
            "name": "pm25",
            "units": "µg/m³",
        },
        "period": {
            "interval": "01:00:00",
            "datetimeFrom": {
                "utc": "2024-01-01T00:00:00Z",
            },
            "datetimeTo": {
                "utc": "2024-01-01T01:00:00Z",
            },
        },
        "flagInfo": {
            "hasFlags": False,
        },
        "coverage": {
            "expectedCount": 1,
            "observedCount": 1,
            "percentComplete": 100.0,
            "percentCoverage": 100.0,
        },
        "coordinates": None,
    }


def validate(records):
    return validate_measurements(
        records,
        "2024-01-01",
        "2024-01-01",
        CONFIG,
    )


def test_leap_day_timeline():
    timestamps = build_expected_timestamps(
        "2024-02-28",
        "2024-03-01",
    )

    assert len(timestamps) == 72


def test_request_end_boundary():
    params = build_request_params(
        "2024-01-01",
        "2024-01-07",
    )

    assert params["datetime_from"] == "2024-01-01T00:00:00Z"
    assert params["datetime_to"] == "2024-01-08T00:00:00Z"


def test_valid_record_with_missing_hours(record):
    quality = validate([record])

    assert quality["valid_unique_hours"] == 1
    assert quality["missing_expected_hours"] == 23
    assert quality["all_returned_records_valid"] is True


@pytest.mark.parametrize(
    "value",
    [-999.0, -1.0, None, True, "20", float("nan"), float("inf")],
)
def test_invalid_concentrations(record, value):
    record["value"] = value

    quality = validate([record])

    assert quality["valid_unique_hours"] == 0
    assert quality["matched_expected_hours"] == 1


def test_extreme_positive_value_preserved(record):
    record["value"] = 985.0

    assert validate([record])["valid_unique_hours"] == 1


def test_source_flagged_record(record):
    record["flagInfo"]["hasFlags"] = True

    quality = validate([record])

    assert quality["source_flagged_records"] == 1
    assert quality["valid_unique_hours"] == 0


def test_unknown_source_flag(record):
    record["flagInfo"] = {}

    quality = validate([record])

    assert quality["unknown_flag_status"] == 1
    assert quality["valid_unique_hours"] == 0


def test_duplicate_timestamps(record):
    quality = validate([record, deepcopy(record)])

    assert quality["duplicate_timestamps"] == 1
    assert quality["valid_unique_hours"] == 0


def test_incorrect_unit(record):
    record["parameter"]["units"] = "ppm"

    quality = validate([record])

    assert quality["invalid_units"] == 1
    assert quality["valid_unique_hours"] == 0


def test_invalid_interval(record):
    record["period"]["datetimeTo"]["utc"] = "2024-01-01T02:00:00Z"

    quality = validate([record])

    assert quality["invalid_intervals"] == 1
    assert quality["valid_unique_hours"] == 0


def test_coverage_metadata_anomaly(record):
    record["coverage"]["percentCoverage"] = 1000.0

    quality = validate([record])

    assert quality["coverage_metadata_anomalies"] == 1
    assert quality["valid_unique_hours"] == 1


def test_empty_observations():
    quality = validate([])

    assert quality["missing_expected_hours"] == 24
    assert quality["valid_unique_hours"] == 0
    assert quality["valid_coverage_percentage"] == 0


def test_perfect_agreement():
    frame = pd.DataFrame(
        {
            "observed_pm25": [10.0, 20.0, 30.0],
            "modelled_pm25": [10.0, 20.0, 30.0],
        }
    )

    metrics = calculate_metrics(frame)

    assert metrics["mae"] == 0
    assert metrics["rmse"] == 0
    assert metrics["mean_bias"] == 0
    assert metrics["pearson_r"] == 1
    assert metrics["r2"] == 1


def test_positive_bias():
    frame = pd.DataFrame(
        {
            "observed_pm25": [10.0, 20.0, 30.0],
            "modelled_pm25": [15.0, 25.0, 35.0],
        }
    )

    metrics = calculate_metrics(frame)

    assert metrics["mae"] == 5
    assert metrics["rmse"] == 5
    assert metrics["mean_bias"] == 5
    assert metrics["pearson_r"] == 1
    assert metrics["r2"] == 0.625


def test_constant_observed_values():
    frame = pd.DataFrame(
        {
            "observed_pm25": [10.0, 10.0],
            "modelled_pm25": [12.0, 14.0],
        }
    )

    metrics = calculate_metrics(frame)

    assert metrics["r2"] is None
    assert metrics["pearson_r"] is None


def test_empty_comparison():
    metrics = calculate_metrics(pd.DataFrame())

    assert metrics["matched_hours"] == 0
    assert metrics["mae"] is None
    assert metrics["rmse"] is None
