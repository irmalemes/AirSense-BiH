"""Inspect historical ingestion coverage and pipeline status."""

from sqlalchemy import text

from airsense.db.session import get_engine


def main() -> int:
    """Print database ingestion statistics."""
    queries = {
        "BRONZE RESPONSES": """
            SELECT source_id, COUNT(*) AS responses
            FROM bronze.raw_responses
            GROUP BY source_id
            ORDER BY source_id
        """,
        "AIR QUALITY COVERAGE": """
            SELECT
                city_id,
                COUNT(*) AS records,
                MIN(timestamp_utc) AS first_hour,
                MAX(timestamp_utc) AS last_hour
            FROM silver.air_quality_hourly
            GROUP BY city_id
            ORDER BY city_id
        """,
        "WEATHER COVERAGE": """
            SELECT
                city_id,
                COUNT(*) AS records,
                MIN(timestamp_utc) AS first_hour,
                MAX(timestamp_utc) AS last_hour
            FROM silver.weather_hourly
            GROUP BY city_id
            ORDER BY city_id
        """,
        "JOINED HISTORICAL COVERAGE": """
            SELECT a.city_id, COUNT(*) AS matched_hours
            FROM silver.air_quality_hourly AS a
            JOIN silver.weather_hourly AS w
              ON a.city_id = w.city_id
             AND a.timestamp_utc = w.timestamp_utc
            WHERE a.source_id = 'open_meteo_air_quality'
              AND w.source_id = 'open_meteo_weather_archive'
            GROUP BY a.city_id
            ORDER BY a.city_id
        """,
        "PIPELINE EXECUTIONS": """
            SELECT
                status,
                COUNT(*) AS runs,
                SUM(rows_received) AS received,
                SUM(rows_loaded) AS loaded,
                SUM(rows_rejected) AS rejected
            FROM monitoring.pipeline_runs
            GROUP BY status
            ORDER BY status
        """,
    }

    with get_engine().connect() as connection:
        for title, query in queries.items():
            print(f"\n{title}")
            print("-" * 70)

            rows = connection.execute(text(query)).mappings().all()

            if not rows:
                print("No records.")

            for row in rows:
                print(dict(row))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
