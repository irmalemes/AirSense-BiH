"""Pipeline execution and historical coverage endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query

from airsense.api.repository import fetch_all

router = APIRouter(tags=["Pipeline Monitoring"])

EXPECTED_HOURS = 17544

RunStatus = Literal[
    "running",
    "success",
    "failed",
    "partial",
]


@router.get("/pipeline/runs")
def pipeline_runs(
    status: RunStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> dict:
    """Return recent pipeline executions."""
    records = fetch_all(
        """
        SELECT
            id,
            flow_name,
            external_run_id,
            status,
            started_at,
            finished_at,
            rows_received,
            rows_loaded,
            rows_rejected,
            EXTRACT(
                EPOCH FROM finished_at - started_at
            ) AS duration_seconds,
            details
        FROM monitoring.pipeline_runs
        WHERE (
            CAST(:status AS TEXT) IS NULL
            OR status = :status
        )
        ORDER BY started_at DESC, id DESC
        LIMIT :limit
        """,
        {
            "status": status,
            "limit": limit,
        },
    )

    summary = fetch_all(
        """
        SELECT
            status,
            COUNT(*) AS run_count,
            SUM(rows_received) AS rows_received,
            SUM(rows_loaded) AS rows_loaded,
            SUM(rows_rejected) AS rows_rejected
        FROM monitoring.pipeline_runs
        GROUP BY status
        ORDER BY status
        """
    )

    return {
        "count": len(records),
        "status_filter": status,
        "summary_scope": "all_recorded_runs",
        "summary": summary,
        "records": records,
    }


@router.get("/pipeline/coverage")
def pipeline_coverage() -> dict:
    """Measure coverage against the historical data target."""
    records = fetch_all(
        """
        WITH air_quality AS (
            SELECT city_id, COUNT(*) AS hours
            FROM silver.air_quality_hourly
            WHERE source_id = 'open_meteo_air_quality'
              AND timestamp_utc >= '2024-01-01T00:00:00Z'
              AND timestamp_utc < '2026-01-01T00:00:00Z'
            GROUP BY city_id
        ),
        weather AS (
            SELECT city_id, COUNT(*) AS hours
            FROM silver.weather_hourly
            WHERE source_id = 'open_meteo_weather_archive'
              AND timestamp_utc >= '2024-01-01T00:00:00Z'
              AND timestamp_utc < '2026-01-01T00:00:00Z'
            GROUP BY city_id
        ),
        joined AS (
            SELECT
                city_id,
                COUNT(*) AS hours,
                MIN(timestamp_utc) AS first_timestamp,
                MAX(timestamp_utc) AS last_timestamp
            FROM gold.hourly_environment
            WHERE timestamp_utc >= '2024-01-01T00:00:00Z'
              AND timestamp_utc < '2026-01-01T00:00:00Z'
            GROUP BY city_id
        )
        SELECT
            c.id AS city_id,
            c.name AS city_name,
            COALESCE(a.hours, 0) AS air_quality_hours,
            COALESCE(w.hours, 0) AS weather_hours,
            COALESCE(j.hours, 0) AS joined_hours,
            j.first_timestamp,
            j.last_timestamp
        FROM reference.cities AS c
        LEFT JOIN air_quality AS a ON c.id = a.city_id
        LEFT JOIN weather AS w ON c.id = w.city_id
        LEFT JOIN joined AS j ON c.id = j.city_id
        ORDER BY c.name
        """
    )

    for record in records:
        record["expected_hours"] = EXPECTED_HOURS

        record["coverage_pct"] = round(
            record["joined_hours"] / EXPECTED_HOURS * 100,
            4,
        )

        record["is_complete"] = (
            record["air_quality_hours"] == EXPECTED_HOURS
            and record["weather_hours"] == EXPECTED_HOURS
            and record["joined_hours"] == EXPECTED_HOURS
        )

    expected_total = EXPECTED_HOURS * len(records)

    joined_total = sum(record["joined_hours"] for record in records)

    complete_cities = sum(record["is_complete"] for record in records)

    return {
        "start_date": "2024-01-01",
        "end_date": "2025-12-31",
        "configured_cities": len(records),
        "complete_cities": complete_cities,
        "expected_joined_hours": expected_total,
        "available_joined_hours": joined_total,
        "coverage_pct": (round(joined_total / expected_total * 100, 4) if expected_total else 0.0),
        "is_complete": (len(records) == 10 and complete_cities == 10),
        "records": records,
    }
