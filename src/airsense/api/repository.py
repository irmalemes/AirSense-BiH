"""Parameterized database queries for the REST API."""

from typing import Any

from sqlalchemy import text

from airsense.db.session import get_engine


def fetch_all(
    query: str,
    params: dict | None = None,
) -> list[dict[str, Any]]:
    """Execute a trusted SQL query with bound parameters."""
    with get_engine().connect() as connection:
        result = connection.execute(
            text(query),
            params or {},
        )

        return [dict(row) for row in result.mappings().all()]


def fetch_one(
    query: str,
    params: dict | None = None,
) -> dict[str, Any] | None:
    """Fetch a single database record."""
    with get_engine().connect() as connection:
        result = connection.execute(
            text(query),
            params or {},
        )

        row = result.mappings().first()

        return dict(row) if row is not None else None


def check_database_connection() -> bool:
    """Verify basic database connectivity."""
    result = fetch_one("SELECT 1 AS connected")

    return bool(result and result["connected"] == 1)


def list_cities() -> list[dict]:
    """Return configured cities."""
    return fetch_all(
        """
        SELECT
            id,
            name,
            country_code,
            latitude,
            longitude,
            timezone
        FROM reference.cities
        ORDER BY name
        """
    )


def get_city(city_id: str) -> dict | None:
    """Return metadata for one city."""
    return fetch_one(
        """
        SELECT
            id,
            name,
            country_code,
            latitude,
            longitude,
            timezone
        FROM reference.cities
        WHERE id = :city_id
        """,
        {"city_id": city_id},
    )


def get_latest_snapshots() -> list[dict]:
    """Return latest available joined environmental records."""
    return fetch_all(
        """
        SELECT *
        FROM gold.city_latest_snapshot
        ORDER BY city_name
        """
    )
