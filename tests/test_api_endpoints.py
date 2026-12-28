"""Tests for analytical and machine learning API endpoints."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from airsense.api.dependencies import require_city
from airsense.api.main import create_app
from airsense.api.routes import analytics, monitoring


@pytest.fixture
def client():
    app = create_app()

    app.dependency_overrides[require_city] = lambda: "sarajevo"

    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize(
    "endpoint",
    ["hourly", "daily", "monthly", "comparison"],
)
def test_historical_endpoints(
    client,
    monkeypatch,
    endpoint,
):
    monkeypatch.setattr(
        analytics,
        "fetch_all",
        lambda *args, **kwargs: [{"pm25": 20.0}],
    )

    response = client.get(f"/api/v1/cities/sarajevo/{endpoint}")

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["aggregation"] == endpoint


def test_invalid_date_range(client):
    response = client.get(
        "/api/v1/cities/sarajevo/hourly",
        params={
            "start_date": "2025-12-31",
            "end_date": "2024-01-01",
        },
    )

    assert response.status_code == 422


def test_invalid_date_format(client):
    response = client.get(
        "/api/v1/cities/sarajevo/hourly",
        params={"start_date": "invalid"},
    )

    assert response.status_code == 422


def test_excessive_date_range(client):
    response = client.get(
        "/api/v1/cities/sarajevo/hourly",
        params={
            "start_date": "2010-01-01",
            "end_date": "2025-12-31",
        },
    )

    assert response.status_code == 422


def test_invalid_limit(client):
    response = client.get(
        "/api/v1/cities/sarajevo/hourly",
        params={"limit": 0},
    )

    assert response.status_code == 422


def test_invalid_offset(client):
    response = client.get(
        "/api/v1/cities/sarajevo/hourly",
        params={"offset": -1},
    )

    assert response.status_code == 422


def test_empty_historical_records(client, monkeypatch):
    monkeypatch.setattr(
        analytics,
        "fetch_all",
        lambda *args, **kwargs: [],
    )

    response = client.get("/api/v1/cities/sarajevo/daily")

    assert response.status_code == 200
    assert response.json()["records"] == []


def test_historical_pagination(client, monkeypatch):
    monkeypatch.setattr(
        analytics,
        "fetch_all",
        lambda *args, **kwargs: [
            {"pm25": 10.0},
            {"pm25": 20.0},
        ],
    )

    response = client.get(
        "/api/v1/cities/sarajevo/hourly",
        params={"limit": 1},
    )

    result = response.json()

    assert result["count"] == 1
    assert result["has_more"] is True


def test_unknown_city(monkeypatch):
    monkeypatch.setattr(
        "airsense.api.dependencies.get_city",
        lambda city_id: None,
    )

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/cities/unknown/hourly")

    assert response.status_code == 404


def test_forecast_model_unavailable(client, monkeypatch):
    def fail():
        raise FileNotFoundError("Missing model.")

    monkeypatch.setattr(
        "airsense.api.routes.forecasting.load_model_bundle",
        fail,
    )

    response = client.get("/api/v1/cities/sarajevo/forecast")

    assert response.status_code == 503


def test_forecast_empty_history(client, monkeypatch):
    monkeypatch.setattr(
        "airsense.api.routes.forecasting.load_model_bundle",
        lambda: {},
    )

    monkeypatch.setattr(
        "airsense.api.routes.forecasting.load_city_history",
        lambda city_id: pd.DataFrame(),
    )

    response = client.get("/api/v1/cities/sarajevo/forecast")

    assert response.status_code == 404


@pytest.mark.parametrize(
    "endpoint",
    ["metrics", "explainability", "anomaly-summary"],
)
def test_missing_model_reports(
    client,
    monkeypatch,
    tmp_path,
    endpoint,
):
    monkeypatch.setattr(
        "airsense.api.routes.models.METRICS_DIR",
        tmp_path,
    )

    response = client.get(f"/api/v1/models/{endpoint}")

    assert response.status_code == 503


def test_model_metrics_report(
    client,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(
        "airsense.api.routes.models.METRICS_DIR",
        tmp_path,
    )

    path = tmp_path / "forecasting_metrics.json"

    path.write_text(
        '{"selected_candidate": "random_forest"}',
        encoding="utf-8",
    )

    response = client.get("/api/v1/models/metrics")

    assert response.status_code == 200

    assert response.json()["selected_candidate"] == "random_forest"


def test_missing_anomaly_artifact(
    client,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(
        "airsense.api.routes.anomalies.ANOMALY_PATH",
        tmp_path / "missing.csv.gz",
    )

    response = client.get("/api/v1/cities/sarajevo/anomalies")

    assert response.status_code == 503


def test_anomaly_filter(client, monkeypatch):
    frame = pd.DataFrame(
        {
            "city_id": ["sarajevo", "sarajevo"],
            "timestamp_utc": pd.date_range(
                "2025-01-01",
                periods=2,
                freq="h",
                tz="UTC",
            ),
            "combined_anomaly": [True, False],
            "pm25": [100.0, 20.0],
        }
    )

    monkeypatch.setattr(
        "airsense.api.routes.anomalies.get_anomaly_scores",
        lambda: frame,
    )

    response = client.get("/api/v1/cities/sarajevo/anomalies")

    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_pipeline_runs(client, monkeypatch):
    monkeypatch.setattr(
        monitoring,
        "fetch_all",
        lambda *args, **kwargs: [],
    )

    response = client.get("/api/v1/pipeline/runs")

    assert response.status_code == 200
    assert response.json()["count"] == 0


def test_invalid_pipeline_status(client):
    response = client.get(
        "/api/v1/pipeline/runs",
        params={"status": "invalid"},
    )

    assert response.status_code == 422


def test_partial_pipeline_coverage(client, monkeypatch):
    monkeypatch.setattr(
        monitoring,
        "fetch_all",
        lambda *args, **kwargs: [
            {
                "city_id": "sarajevo",
                "city_name": "Sarajevo",
                "air_quality_hours": 17544,
                "weather_hours": 8772,
                "joined_hours": 8772,
                "first_timestamp": None,
                "last_timestamp": None,
            }
        ],
    )

    response = client.get("/api/v1/pipeline/coverage")

    result = response.json()

    assert response.status_code == 200
    assert result["coverage_pct"] == 50.0
    assert result["is_complete"] is False


def test_complete_pipeline_coverage(client, monkeypatch):
    monkeypatch.setattr(
        monitoring,
        "fetch_all",
        lambda *args, **kwargs: [
            {
                "city_id": f"city_{index}",
                "city_name": f"City {index}",
                "air_quality_hours": 17544,
                "weather_hours": 17544,
                "joined_hours": 17544,
                "first_timestamp": None,
                "last_timestamp": None,
            }
            for index in range(10)
        ],
    )

    response = client.get("/api/v1/pipeline/coverage")

    result = response.json()

    assert response.status_code == 200
    assert result["coverage_pct"] == 100.0
    assert result["is_complete"] is True
    assert result["available_joined_hours"] == 175440


def test_all_routes_registered(client):
    response = client.get("/openapi.json")

    paths = response.json()["paths"]

    expected = {
        "/api/v1/cities/{city_id}/hourly",
        "/api/v1/cities/{city_id}/daily",
        "/api/v1/cities/{city_id}/monthly",
        "/api/v1/cities/{city_id}/comparison",
        "/api/v1/cities/{city_id}/forecast",
        "/api/v1/cities/{city_id}/anomalies",
        "/api/v1/models/metrics",
        "/api/v1/models/explainability",
        "/api/v1/models/anomaly-summary",
        "/api/v1/pipeline/runs",
        "/api/v1/pipeline/coverage",
    }

    assert expected.issubset(paths)
