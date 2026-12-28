"""Tests for historical availability and data quality validation."""

import pandas as pd
import pytest
from scripts.probe_historical_availability import (
    build_expected_timestamps,
    build_historical_params,
    build_run_summary,
    calculate_expected_hours,
    is_finite_number,
    normalize_unit,
    validate_historical_response,
)

START_DATE = "2024-02-29"
END_DATE = "2024-02-29"


@pytest.fixture
def city():
    """Return a synthetic city configuration."""
    return {
        "id": "sarajevo",
        "name": "Sarajevo",
        "latitude": 43.8563,
        "longitude": 18.4131,
    }


@pytest.fixture
def air_quality_payload():
    """Return a valid hourly air quality response."""
    timestamps = pd.date_range(
        start=START_DATE,
        periods=24,
        freq="h",
        tz="UTC",
    )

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
            "time": timestamps.strftime("%Y-%m-%dT%H:%M").tolist(),
            "pm2_5": [20.0] * 24,
            "pm10": [30.0] * 24,
        },
    }


@pytest.fixture
def weather_payload(air_quality_payload):
    """Return a valid hourly weather response."""
    return {
        "timezone": "GMT",
        "utc_offset_seconds": 0,
        "hourly_units": {
            "time": "iso8601",
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "wind_speed_10m": "km/h",
            "wind_direction_10m": "°",
            "precipitation": "mm",
            "surface_pressure": "hPa",
        },
        "hourly": {
            "time": air_quality_payload["hourly"]["time"],
            "temperature_2m": [-5.0] * 24,
            "relative_humidity_2m": [80] * 24,
            "wind_speed_10m": [5.0] * 24,
            "wind_direction_10m": [180] * 24,
            "precipitation": [0.0] * 24,
            "surface_pressure": [950.0] * 24,
        },
    }


def validate_air_quality(payload):
    """Validate the synthetic air quality payload."""
    return validate_historical_response(
        payload,
        ["pm2_5", "pm10"],
        START_DATE,
        END_DATE,
    )


def validate_weather(payload):
    """Validate the synthetic weather payload."""
    return validate_historical_response(
        payload,
        [
            "temperature_2m",
            "relative_humidity_2m",
            "wind_speed_10m",
            "wind_direction_10m",
            "precipitation",
            "surface_pressure",
        ],
        START_DATE,
        END_DATE,
    )


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ("2024-01-01", "2024-01-01", 24),
        ("2024-01-01", "2024-01-07", 168),
        ("2024-02-28", "2024-03-01", 72),
        ("2025-02-28", "2025-03-01", 48),
        ("2024-01-01", "2024-12-31", 8784),
        ("2025-01-01", "2025-12-31", 8760),
        ("2024-01-01", "2025-12-31", 17544),
    ],
)
def test_expected_hours(start, end, expected):
    assert calculate_expected_hours(start, end) == expected


def test_reversed_date_range():
    with pytest.raises(ValueError, match="End date"):
        calculate_expected_hours(
            "2024-03-01",
            "2024-02-28",
        )


def test_invalid_calendar_date():
    with pytest.raises(ValueError):
        calculate_expected_hours(
            "2025-02-29",
            "2025-03-01",
        )


def test_expected_timestamps():
    timestamps = build_expected_timestamps(
        "2024-02-28",
        "2024-03-01",
    )

    assert len(timestamps) == 72
    assert str(timestamps.tz) == "UTC"
    assert timestamps.is_unique
    assert timestamps.is_monotonic_increasing

    assert timestamps[0] == pd.Timestamp("2024-02-28T00:00:00Z")

    assert timestamps[-1] == pd.Timestamp("2024-03-01T23:00:00Z")

    assert pd.Timestamp("2024-02-29T12:00:00Z") in timestamps


def test_air_quality_request_parameters(city):
    params = build_historical_params(
        "open_meteo_air_quality",
        {"hourly_variables": ["pm2_5", "pm10"]},
        city,
        START_DATE,
        END_DATE,
    )

    assert params["latitude"] == city["latitude"]
    assert params["longitude"] == city["longitude"]
    assert params["domains"] == "cams_europe"
    assert params["timezone"] == "UTC"
    assert params["hourly"] == "pm2_5,pm10"
    assert params["start_date"] == START_DATE
    assert params["end_date"] == END_DATE
    assert "models" not in params


def test_weather_request_parameters(city):
    params = build_historical_params(
        "open_meteo_weather_archive",
        {"hourly_variables": ["temperature_2m"]},
        city,
        START_DATE,
        END_DATE,
    )

    assert params["models"] == "era5"
    assert params["timezone"] == "UTC"
    assert params["temperature_unit"] == "celsius"
    assert params["wind_speed_unit"] == "kmh"
    assert params["precipitation_unit"] == "mm"
    assert "domains" not in params


def test_unsupported_historical_source(city):
    with pytest.raises(
        ValueError,
        match="Unsupported historical source",
    ):
        build_historical_params(
            "unknown_source",
            {"hourly_variables": ["pm2_5"]},
            city,
            START_DATE,
            END_DATE,
        )


@pytest.mark.parametrize(
    "unit",
    ["μg/m³", "µg/m³", " µg/m³ "],
)
def test_unit_normalization(unit):
    assert normalize_unit(unit) == "μg/m³"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, True),
        (10, True),
        (-5.5, True),
        (2.5, True),
        (None, False),
        (True, False),
        (False, False),
        ("10.0", False),
        (float("nan"), False),
        (float("inf"), False),
        (float("-inf"), False),
    ],
)
def test_finite_number_validation(value, expected):
    assert is_finite_number(value) is expected


def test_valid_air_quality_response(air_quality_payload):
    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is True
    assert result["timestamps_match"] is True
    assert result["expected_hours"] == 24
    assert result["returned_hours"] == 24
    assert result["matched_hours"] == 24
    assert result["temporal_coverage_percentage"] == 100.0
    assert result["expected_values"] == 48
    assert result["returned_values"] == 48
    assert result["valid_numeric_values"] == 48
    assert result["missing_values"] == 0
    assert result["invalid_numeric_values"] == 0
    assert result["range_violations"] == 0


def test_valid_weather_response(weather_payload):
    result = validate_weather(weather_payload)

    assert result["quality_passed"] is True
    assert result["expected_values"] == 144
    assert result["valid_numeric_values"] == 144
    assert result["range_violations"] == 0


def test_missing_boundary_hour(air_quality_payload):
    for variable in ("time", "pm2_5", "pm10"):
        air_quality_payload["hourly"][variable].pop()

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["timestamps_match"] is False
    assert result["returned_hours"] == 23
    assert result["missing_expected_hours"] == 1

    assert result["temporal_coverage_percentage"] == pytest.approx(95.8333)


def test_duplicate_timestamp(air_quality_payload):
    timestamps = air_quality_payload["hourly"]["time"]
    timestamps[5] = timestamps[4]

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["duplicate_timestamps"] == 1
    assert result["missing_expected_hours"] == 1
    assert result["matched_hours"] == 23


def test_unexpected_timestamp(air_quality_payload):
    air_quality_payload["hourly"]["time"][-1] = "2024-03-01T00:00"

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["unexpected_hours"] == 1
    assert result["missing_expected_hours"] == 1


def test_invalid_timestamp(air_quality_payload):
    air_quality_payload["hourly"]["time"][0] = "invalid"

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["invalid_timestamps"] == 1
    assert result["missing_expected_hours"] == 1


def test_non_chronological_timestamps(air_quality_payload):
    timestamps = air_quality_payload["hourly"]["time"]

    timestamps[0], timestamps[1] = (
        timestamps[1],
        timestamps[0],
    )

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["timestamps_match"] is False
    assert result["temporal_coverage_percentage"] == 100.0


def test_missing_variable(air_quality_payload):
    del air_quality_payload["hourly"]["pm10"]

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["schema_valid"] is False
    assert result["variables"]["pm10"]["available"] is False
    assert result["returned_values"] == 24


def test_missing_numeric_value(air_quality_payload):
    air_quality_payload["hourly"]["pm2_5"][0] = None

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["missing_values"] == 1
    assert result["valid_numeric_values"] == 47


@pytest.mark.parametrize(
    "invalid_value",
    [
        "20.0",
        True,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_invalid_numeric_value(
    air_quality_payload,
    invalid_value,
):
    air_quality_payload["hourly"]["pm2_5"][0] = invalid_value

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["invalid_numeric_values"] == 1
    assert result["valid_numeric_values"] == 47


def test_mismatched_array_length(air_quality_payload):
    air_quality_payload["hourly"]["pm10"].pop()

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["returned_values"] == 47
    assert result["variables"]["pm10"]["length_matches"] is False


def test_negative_pollutant_concentration(air_quality_payload):
    air_quality_payload["hourly"]["pm2_5"][0] = -1.0

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["range_violations"] == 1
    assert result["valid_numeric_values"] == 48


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("relative_humidity_2m", -1),
        ("relative_humidity_2m", 101),
        ("wind_direction_10m", -1),
        ("wind_direction_10m", 361),
        ("wind_speed_10m", -1.0),
        ("precipitation", -0.1),
        ("surface_pressure", 0.0),
        ("surface_pressure", -10.0),
    ],
)
def test_weather_range_violations(
    weather_payload,
    variable,
    value,
):
    weather_payload["hourly"][variable][0] = value

    result = validate_weather(weather_payload)

    assert result["quality_passed"] is False
    assert result["range_violations"] == 1
    assert result["variables"][variable]["range_violation_count"] == 1


def test_negative_temperature_is_allowed(weather_payload):
    weather_payload["hourly"]["temperature_2m"][0] = -20.0

    result = validate_weather(weather_payload)

    assert result["quality_passed"] is True
    assert result["range_violations"] == 0


def test_high_pollution_value_is_preserved(air_quality_payload):
    air_quality_payload["hourly"]["pm2_5"][0] = 500.0

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is True
    assert result["range_violations"] == 0
    assert air_quality_payload["hourly"]["pm2_5"][0] == 500.0


def test_incorrect_unit(air_quality_payload):
    air_quality_payload["hourly_units"]["pm2_5"] = "mg/m³"

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["variables"]["pm2_5"]["unit_matches"] is False


def test_missing_unit(air_quality_payload):
    del air_quality_payload["hourly_units"]["pm2_5"]

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["variables"]["pm2_5"]["unit_matches"] is False


def test_equivalent_micro_symbol(air_quality_payload):
    air_quality_payload["hourly_units"]["pm2_5"] = "µg/m³"

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is True


def test_incorrect_utc_offset(air_quality_payload):
    air_quality_payload["utc_offset_seconds"] = 3600

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["utc_offset_valid"] is False


def test_missing_utc_offset(air_quality_payload):
    del air_quality_payload["utc_offset_seconds"]

    result = validate_air_quality(air_quality_payload)

    assert result["quality_passed"] is False
    assert result["utc_offset_valid"] is False


def test_successful_run_summary(city, air_quality_payload):
    quality = validate_air_quality(air_quality_payload)

    reports = [
        {
            "status": "success",
            "start_date": START_DATE,
            "end_date": END_DATE,
            "request_params": {
                "hourly": "pm2_5,pm10",
            },
            "quality": quality,
        }
    ]

    summary = build_run_summary(
        reports,
        "synthetic_run",
        city,
    )

    assert summary["all_requests_passed"] is True
    assert summary["total_requests"] == 1
    assert summary["successful_requests"] == 1
    assert summary["expected_hourly_records"] == 24
    assert summary["returned_hourly_records"] == 24
    assert summary["expected_values"] == 48
    assert summary["valid_numeric_values"] == 48
    assert summary["unchecked_requests"] == 0


def test_failed_request_summary(city):
    reports = [
        {
            "status": "failed",
            "start_date": START_DATE,
            "end_date": END_DATE,
            "request_params": {
                "hourly": "pm2_5,pm10",
            },
        }
    ]

    summary = build_run_summary(
        reports,
        "synthetic_run",
        city,
    )

    assert summary["all_requests_passed"] is False
    assert summary["failed_requests"] == 1
    assert summary["expected_hourly_records"] == 24
    assert summary["returned_hourly_records"] == 0
    assert summary["expected_values"] == 48
    assert summary["returned_values"] == 0
    assert summary["unchecked_requests"] == 1


def test_quality_warning_summary(city, air_quality_payload):
    air_quality_payload["hourly"]["pm2_5"][0] = None

    quality = validate_air_quality(air_quality_payload)

    reports = [
        {
            "status": "quality_warning",
            "start_date": START_DATE,
            "end_date": END_DATE,
            "request_params": {
                "hourly": "pm2_5,pm10",
            },
            "quality": quality,
        }
    ]

    summary = build_run_summary(
        reports,
        "synthetic_run",
        city,
    )

    assert summary["all_requests_passed"] is False
    assert summary["requests_with_warnings"] == 1
    assert summary["missing_values"] == 1
    assert summary["valid_numeric_values"] == 47
    assert summary["unchecked_requests"] == 0


def test_empty_run_summary(city):
    summary = build_run_summary(
        [],
        "synthetic_run",
        city,
    )

    assert summary["all_requests_passed"] is False
    assert summary["total_requests"] == 0
    assert summary["expected_values"] == 0
    assert summary["returned_values"] == 0
