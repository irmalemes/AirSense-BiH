"""HTTP client for the AirSense REST API."""

import os
from typing import Any

import httpx
import streamlit as st

API_BASE_URL = os.getenv(
    "API_BASE_URL",
    "http://127.0.0.1:8000",
).rstrip("/")

REQUEST_TIMEOUT = 30.0


class APIError(RuntimeError):
    """Represent a controlled API request failure."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code


@st.cache_data(ttl=60, show_spinner=False)
def get_json(
    endpoint: str,
    params: dict | None = None,
) -> Any:
    """Fetch and temporarily cache API data."""
    url = f"{API_BASE_URL}/{endpoint.lstrip('/')}"

    try:
        response = httpx.get(
            url,
            params=params,
            timeout=REQUEST_TIMEOUT,
        )

        response.raise_for_status()

        return response.json()

    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code

        try:
            message = exc.response.json().get(
                "detail",
                "API request failed.",
            )
        except (ValueError, AttributeError):
            message = "API request failed."

        raise APIError(
            str(message),
            status_code,
        ) from exc

    except httpx.RequestError as exc:
        raise APIError("Unable to connect to the AirSense API.") from exc

    except ValueError as exc:
        raise APIError("The API returned an invalid response.") from exc


def get_cities() -> list[dict]:
    """Return configured cities."""
    return get_json("/api/v1/cities")


def get_overview() -> dict:
    """Return historical environmental snapshots."""
    return get_json("/api/v1/overview")


def get_coverage() -> dict:
    """Return historical ingestion coverage."""
    return get_json("/api/v1/pipeline/coverage")


def get_history(
    city_id: str,
    aggregation: str,
    start_date: str,
    end_date: str,
) -> dict:
    """Return historical city records."""
    allowed = {
        "hourly",
        "daily",
        "monthly",
        "comparison",
    }

    if aggregation not in allowed:
        raise ValueError("Unsupported aggregation.")

    return get_json(
        f"/api/v1/cities/{city_id}/{aggregation}",
        {
            "start_date": start_date,
            "end_date": end_date,
        },
    )


def get_forecast(city_id: str) -> dict:
    """Return the latest historical-origin forecast."""
    return get_json(f"/api/v1/cities/{city_id}/forecast")


def get_anomalies(
    city_id: str,
    flagged_only: bool = True,
) -> dict:
    """Return historical anomaly candidates."""
    return get_json(
        f"/api/v1/cities/{city_id}/anomalies",
        {"flagged_only": flagged_only},
    )


def get_model_metrics() -> dict:
    """Return final forecasting metrics."""
    return get_json("/api/v1/models/metrics")


def get_explainability() -> dict:
    """Return final SHAP explanations."""
    return get_json("/api/v1/models/explainability")


def get_anomaly_summary() -> dict:
    """Return final anomaly detection statistics."""
    return get_json("/api/v1/models/anomaly-summary")


def get_pipeline_runs(
    status: str | None = None,
    limit: int = 100,
) -> dict:
    """Return recent pipeline executions."""
    params = {"limit": limit}

    if status is not None:
        params["status"] = status

    return get_json(
        "/api/v1/pipeline/runs",
        params,
    )
