"""Tests for frontend utilities and API contracts."""

import pytest
from frontend import api_client
from frontend.components import (
    format_concentration,
    format_number,
    pm25_color,
)


def test_format_number():
    assert format_number(175440) == "175,440"


def test_format_missing_number():
    assert format_number(None) == "N/A"


def test_format_concentration():
    assert format_concentration(25.123) == "25.1 µg/m³"


def test_missing_concentration():
    assert format_concentration(None) == "N/A"


@pytest.mark.parametrize(
    "value,expected",
    [
        (5, [16, 185, 129, 210]),
        (15, [56, 189, 248, 210]),
        (30, [245, 158, 11, 210]),
        (75, [249, 115, 22, 210]),
        (150, [239, 68, 68, 210]),
    ],
)
def test_pm25_visualization_color(value, expected):
    assert pm25_color(value) == expected


def test_invalid_aggregation():
    with pytest.raises(ValueError):
        api_client.get_history(
            "sarajevo",
            "invalid",
            "2024-01-01",
            "2025-12-31",
        )


def test_api_error_status():
    error = api_client.APIError(
        "Unavailable",
        503,
    )

    assert error.status_code == 503
    assert str(error) == "Unavailable"


def test_cities_endpoint(monkeypatch):
    monkeypatch.setattr(
        api_client,
        "get_json",
        lambda endpoint: {"endpoint": endpoint},
    )

    assert api_client.get_cities() == {
        "endpoint": "/api/v1/cities",
    }


def test_forecast_endpoint(monkeypatch):
    monkeypatch.setattr(
        api_client,
        "get_json",
        lambda endpoint: {"endpoint": endpoint},
    )

    assert api_client.get_forecast("vitez") == {
        "endpoint": "/api/v1/cities/vitez/forecast",
    }


def test_history_parameters(monkeypatch):
    monkeypatch.setattr(
        api_client,
        "get_json",
        lambda endpoint, params: {
            "endpoint": endpoint,
            "params": params,
        },
    )

    result = api_client.get_history(
        "sarajevo",
        "daily",
        "2024-01-01",
        "2025-12-31",
    )

    assert result["endpoint"] == ("/api/v1/cities/sarajevo/daily")

    assert result["params"]["start_date"] == "2024-01-01"


def test_pipeline_status_filter(monkeypatch):
    monkeypatch.setattr(
        api_client,
        "get_json",
        lambda endpoint, params: params,
    )

    result = api_client.get_pipeline_runs(
        status="failed",
        limit=20,
    )

    assert result == {
        "status": "failed",
        "limit": 20,
    }
