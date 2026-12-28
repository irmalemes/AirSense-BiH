"""Tests for the AirSense API foundation."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from airsense.api.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


def test_root(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["service"] == "AirSense BiH API"


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_health_contains_version(client):
    response = client.get("/health")

    assert response.json()["version"]


def test_readiness_success(client, monkeypatch):
    monkeypatch.setattr(
        "airsense.api.routes.health.check_database_connection",
        lambda: True,
    )

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["database"] == "connected"


def test_readiness_unavailable(client, monkeypatch):
    monkeypatch.setattr(
        "airsense.api.routes.health.check_database_connection",
        lambda: False,
    )

    response = client.get("/ready")

    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"


def test_readiness_database_error(client, monkeypatch):
    def fail():
        raise SQLAlchemyError("Database unavailable.")

    monkeypatch.setattr(
        "airsense.api.routes.health.check_database_connection",
        fail,
    )

    response = client.get("/ready")

    assert response.status_code == 503


def test_cities(client, monkeypatch):
    monkeypatch.setattr(
        "airsense.api.routes.cities.list_cities",
        lambda: [
            {
                "id": "sarajevo",
                "name": "Sarajevo",
                "country_code": "BA",
                "latitude": 43.8563,
                "longitude": 18.4131,
                "timezone": "Europe/Sarajevo",
            },
        ],
    )

    response = client.get("/api/v1/cities")

    assert response.status_code == 200
    assert response.json()[0]["id"] == "sarajevo"


def test_empty_cities(client, monkeypatch):
    monkeypatch.setattr(
        "airsense.api.routes.cities.list_cities",
        lambda: [],
    )

    response = client.get("/api/v1/cities")

    assert response.status_code == 200
    assert response.json() == []


def test_overview_metadata(client, monkeypatch):
    monkeypatch.setattr(
        "airsense.api.routes.cities.get_latest_snapshots",
        lambda: [],
    )

    response = client.get("/api/v1/overview")

    assert response.status_code == 200
    assert response.json()["is_live"] is False
    assert response.json()["data_type"] == "modelled"


def test_database_error_is_sanitized(client, monkeypatch):
    def fail():
        raise SQLAlchemyError("Internal database details.")

    monkeypatch.setattr(
        "airsense.api.routes.cities.list_cities",
        fail,
    )

    response = client.get("/api/v1/cities")

    assert response.status_code == 503
    assert "Internal database details" not in response.text


def test_openapi_schema(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/health" in paths
    assert "/api/v1/cities" in paths


def test_swagger_documentation(client):
    response = client.get("/docs")

    assert response.status_code == 200


def test_unknown_endpoint(client):
    response = client.get("/unknown")

    assert response.status_code == 404
