"""Inspect Gold analytical views and data coverage."""

import sys

from sqlalchemy import text

from airsense.db.session import get_engine

QUERIES = {
    "GOLD VIEWS": """
        SELECT table_name
        FROM information_schema.views
        WHERE table_schema = 'gold'
        ORDER BY table_name
    """,
    "HOURLY ENVIRONMENT COVERAGE": """
        SELECT
            city_id,
            COUNT(*) AS records,
            MIN(timestamp_utc) AS first_hour,
            MAX(timestamp_utc) AS last_hour
        FROM gold.hourly_environment
        GROUP BY city_id
        ORDER BY city_id
    """,
    "DAILY STATISTICS COVERAGE": """
        SELECT
            city_id,
            COUNT(*) AS available_days,
            COUNT(*) FILTER (
                WHERE is_complete
            ) AS complete_days,
            COUNT(*) FILTER (
                WHERE NOT is_complete
            ) AS incomplete_days
        FROM gold.daily_city_statistics
        GROUP BY city_id
        ORDER BY city_id
    """,
    "MONTHLY STATISTICS COVERAGE": """
        SELECT
            city_id,
            COUNT(*) AS available_months,
            COUNT(*) FILTER (
                WHERE is_complete
            ) AS complete_months
        FROM gold.monthly_city_statistics
        GROUP BY city_id
        ORDER BY city_id
    """,
    "LATEST CITY SNAPSHOTS": """
        SELECT
            city_id,
            timestamp_utc,
            ROUND(pm25::numeric, 2) AS pm25,
            ROUND(pm10::numeric, 2) AS pm10
        FROM gold.city_latest_snapshot
        ORDER BY city_id
    """,
    "OBSERVED VS MODELLED": """
        SELECT
            city_id,
            COUNT(*) AS matched_hours,
            ROUND(
                AVG(absolute_error)::numeric, 4
            ) AS mae,
            ROUND(
                SQRT(AVG(squared_error))::numeric, 4
            ) AS rmse,
            ROUND(
                AVG(signed_error)::numeric, 4
            ) AS bias,
            ROUND(
                CORR(
                    observed_pm25,
                    modelled_pm25
                )::numeric, 4
            ) AS pearson_r
        FROM gold.observed_modelled_comparison
        GROUP BY city_id
        ORDER BY city_id
    """,
    "GOLD TOTALS": """
        SELECT
            (
                SELECT COUNT(*)
                FROM gold.hourly_environment
            ) AS hourly_records,
            (
                SELECT COUNT(*)
                FROM gold.daily_city_statistics
            ) AS daily_records,
            (
                SELECT COUNT(*)
                FROM gold.monthly_city_statistics
            ) AS monthly_records,
            (
                SELECT COUNT(*)
                FROM gold.city_latest_snapshot
            ) AS city_snapshots,
            (
                SELECT COUNT(*)
                FROM gold.observed_modelled_comparison
            ) AS comparison_records
    """,
}


def main() -> int:
    """Print analytical coverage and source agreement."""
    engine = get_engine()

    with engine.connect() as connection:
        for title, query in QUERIES.items():
            print(f"\n{title}")
            print("-" * 70)

            rows = connection.execute(text(query)).mappings().all()

            if not rows:
                print("No records.")
                continue

            for row in rows:
                print(dict(row))

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
