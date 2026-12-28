"""Core ingestion and orchestration tests."""

import httpx
import pytest

from airsense.ingestion.bronze import canonical_hash
from airsense.ingestion.client import retry_delay
from airsense.ingestion.silver import upsert_hourly
from airsense.orchestration.historical import (
    build_params,
    expected_hours,
)
from airsense.transformation.hourly import transform_hourly


def test_hash_is_deterministic():
    assert canonical_hash({"a": 1, "b": 2}) == canonical_hash({"b": 2, "a": 1})


def test_changed_payload_changes_hash():
    assert canonical_hash({"value": 10}) != canonical_hash({"value": 11})


def test_nonfinite_json_rejected():
    with pytest.raises(ValueError):
        canonical_hash({"value": float("nan")})


def test_retry_after_header():
    response = httpx.Response(
        429,
        headers={"Retry-After": "10"},
    )

    assert retry_delay(response, 2) == 10


def test_retry_fallback():
    assert retry_delay(None, 4) == 4


def test_invalid_retry_header():
    response = httpx.Response(
        503,
        headers={"Retry-After": "invalid"},
    )

    assert retry_delay(response, 2) == 2


def test_leap_year_hours():
    assert (
        expected_hours(
            "2024-02-01",
            "2024-02-29",
        )
        == 696
    )


def test_two_year_hours():
    assert (
        expected_hours(
            "2024-01-01",
            "2025-12-31",
        )
        == 17544
    )


def test_invalid_date_range():
    with pytest.raises(ValueError):
        expected_hours(
            "2025-01-01",
            "2024-01-01",
        )


@pytest.mark.parametrize(
    ("source_id", "key", "value"),
    [
        (
            "open_meteo_air_quality",
            "domains",
            "cams_europe",
        ),
        (
            "open_meteo_weather_archive",
            "models",
            "era5",
        ),
    ],
)
def test_historical_request_params(
    source_id,
    key,
    value,
):
    params = build_params(
        source_id,
        {"hourly_variables": ["example"]},
        {"latitude": 43.85, "longitude": 18.41},
        "2024-01-01",
        "2024-01-31",
    )

    assert params[key] == value
    assert params["timezone"] == "UTC"
    assert params["start_date"] == "2024-01-01"


def test_unsupported_transformation_source():
    with pytest.raises(ValueError):
        transform_hourly(
            {},
            "unsupported",
            "sarajevo",
            "2024-01-01",
            "2024-01-01",
            1,
        )


def test_empty_silver_batch():
    assert (
        upsert_hourly(
            "open_meteo_air_quality",
            [],
        )
        == 0
    )


def test_invalid_batch_size():
    with pytest.raises(ValueError):
        upsert_hourly(
            "open_meteo_air_quality",
            [],
            batch_size=0,
        )
