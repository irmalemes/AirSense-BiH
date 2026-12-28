"""Unit tests for Open-Meteo source discovery."""

from copy import deepcopy

import pytest
from scripts.probe_open_meteo import (
    build_request_params,
    inspect_hourly_data,
)


@pytest.fixture
def sample_payload() -> dict:
    """Return a synthetic hourly API response for unit testing."""
    return {
        "latitude": 43.9,
        "longitude": 18.4,
        "timezone": "GMT",
        "utc_offset_seconds": 0,
        "hourly_units": {
            "time": "iso8601",
            "pm2_5": "μg/m³",
            "pm10": "μg/m³",
        },
        "hourly": {
            "time": [
                "2025-01-01T00:00",
                "2025-01-01T01:00",
                "2025-01-01T02:00",
                "2025-01-01T03:00",
            ],
            "pm2_5": [10.0, 20.0, 30.0, 40.0],
            "pm10": [15.0, 25.0, 35.0, 45.0],
        },
    }


def test_valid_hourly_response(sample_payload: dict) -> None:
    """Accept a structurally valid hourly response."""
    result = inspect_hourly_data(
        sample_payload,
        ["pm2_5", "pm10"],
    )

    assert result["schema_valid"] is True
    assert result["row_count"] == 4
    assert result["missing_hours"] == 0
    assert result["duplicate_timestamps"] == 0
    assert result["invalid_timestamps"] == 0
    assert result["irregular_intervals"] == 0
    assert result["chronological_order"] is True

    pm25 = result["variables"]["pm2_5"]

    assert pm25["missing_count"] == 0
    assert pm25["invalid_numeric_count"] == 0
    assert pm25["min"] == 10.0
    assert pm25["max"] == 40.0
    assert pm25["mean"] == 25.0


def test_missing_pollutant(sample_payload: dict) -> None:
    """Detect a missing expected pollutant."""
    payload = deepcopy(sample_payload)
    del payload["hourly"]["pm10"]

    result = inspect_hourly_data(
        payload,
        ["pm2_5", "pm10"],
    )

    assert result["schema_valid"] is False
    assert result["variables"]["pm10"]["available"] is False


def test_missing_values(sample_payload: dict) -> None:
    """Detect null pollutant values."""
    payload = deepcopy(sample_payload)
    payload["hourly"]["pm2_5"][1] = None

    result = inspect_hourly_data(payload, ["pm2_5"])
    variable = result["variables"]["pm2_5"]

    assert variable["missing_count"] == 1
    assert variable["missing_percentage"] == 25.0
    assert variable["invalid_numeric_count"] == 0


def test_invalid_numeric_values(sample_payload: dict) -> None:
    """Detect non-numeric pollutant values."""
    payload = deepcopy(sample_payload)
    payload["hourly"]["pm2_5"][1] = "invalid"

    result = inspect_hourly_data(payload, ["pm2_5"])
    variable = result["variables"]["pm2_5"]

    assert variable["invalid_numeric_count"] == 1
    assert variable["missing_count"] == 0


def test_duplicate_timestamps(sample_payload: dict) -> None:
    """Detect repeated timestamps."""
    payload = deepcopy(sample_payload)

    payload["hourly"]["time"][2] = payload["hourly"]["time"][1]

    result = inspect_hourly_data(payload, ["pm2_5"])

    assert result["duplicate_timestamps"] == 1


def test_missing_hours(sample_payload: dict) -> None:
    """Detect gaps in an hourly time series."""
    payload = deepcopy(sample_payload)

    payload["hourly"]["time"] = [
        "2025-01-01T00:00",
        "2025-01-01T01:00",
        "2025-01-01T03:00",
        "2025-01-01T04:00",
    ]

    result = inspect_hourly_data(payload, ["pm2_5"])

    assert result["missing_hours"] == 1
    assert result["irregular_intervals"] == 1


def test_invalid_timestamps(sample_payload: dict) -> None:
    """Detect malformed timestamps."""
    payload = deepcopy(sample_payload)
    payload["hourly"]["time"][1] = "invalid-timestamp"

    result = inspect_hourly_data(payload, ["pm2_5"])

    assert result["invalid_timestamps"] == 1


def test_non_chronological_timestamps(
    sample_payload: dict,
) -> None:
    """Detect timestamps that are not chronologically ordered."""
    payload = deepcopy(sample_payload)

    timestamps = payload["hourly"]["time"]
    timestamps[1], timestamps[2] = timestamps[2], timestamps[1]

    result = inspect_hourly_data(payload, ["pm2_5"])

    assert result["chronological_order"] is False


def test_mismatched_array_lengths(sample_payload: dict) -> None:
    """Detect inconsistent timestamp and value counts."""
    payload = deepcopy(sample_payload)
    payload["hourly"]["pm2_5"].pop()

    result = inspect_hourly_data(payload, ["pm2_5"])

    assert result["schema_valid"] is False

    assert result["variables"]["pm2_5"]["length_matches_timestamps"] is False


def test_missing_units(sample_payload: dict) -> None:
    """Detect missing measurement units."""
    payload = deepcopy(sample_payload)
    del payload["hourly_units"]["pm2_5"]

    result = inspect_hourly_data(payload, ["pm2_5"])

    assert result["schema_valid"] is False
    assert result["variables"]["pm2_5"]["unit"] is None


def test_missing_hourly_object() -> None:
    """Reject a response without hourly data."""
    with pytest.raises(
        ValueError,
        match="does not contain an hourly object",
    ):
        inspect_hourly_data({}, ["pm2_5"])


def test_empty_timestamps(sample_payload: dict) -> None:
    """Reject a response without timestamps."""
    payload = deepcopy(sample_payload)
    payload["hourly"]["time"] = []

    with pytest.raises(
        ValueError,
        match="no hourly timestamps",
    ):
        inspect_hourly_data(payload, ["pm2_5"])


def test_air_quality_request_parameters() -> None:
    """Verify the air quality discovery request parameters."""
    source = {
        "hourly_variables": ["pm2_5", "pm10"],
    }

    city = {
        "latitude": 43.8563,
        "longitude": 18.4131,
    }

    params = build_request_params(
        "open_meteo_air_quality",
        source,
        city,
    )

    assert params["latitude"] == 43.8563
    assert params["longitude"] == 18.4131
    assert params["hourly"] == "pm2_5,pm10"
    assert params["timezone"] == "UTC"
    assert params["past_days"] == 3
    assert params["forecast_days"] == 1
