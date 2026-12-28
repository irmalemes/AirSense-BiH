"""Verify database connectivity, schema, and reference metadata."""

from sqlalchemy import inspect, text

from airsense.db.session import get_engine

EXPECTED_TABLES = {
    "reference": {
        "cities",
        "data_sources",
    },
    "bronze": {
        "raw_responses",
    },
    "silver": {
        "air_quality_hourly",
        "weather_hourly",
        "observed_pm25_hourly",
    },
    "gold": set(),
    "monitoring": {
        "pipeline_runs",
    },
}


def main() -> int:
    """Check database readiness."""
    engine = get_engine()

    with engine.connect() as connection:
        version = connection.scalar(text("SELECT version()"))

        timezone = connection.scalar(text("SHOW timezone"))

        inspector = inspect(connection)
        schemas = set(inspector.get_schema_names())

        print("=" * 70)
        print("AIRSENSE DATABASE HEALTH CHECK")
        print("=" * 70)
        print(f"Database version: {version}")
        print(f"Database timezone: {timezone}")

        missing = []

        for schema, expected in EXPECTED_TABLES.items():
            if schema not in schemas:
                missing.append(schema)
                continue

            actual = set(inspector.get_table_names(schema=schema))

            print(f"\nSchema: {schema}")

            if not actual:
                print("  No tables yet")

            for table in sorted(actual):
                print(f"  {table}")

            for table in expected - actual:
                missing.append(f"{schema}.{table}")

        if missing:
            print(f"\nMissing database objects: {missing}")
            return 1

        print("\nTABLE COUNTS")

        counts = {}

        for schema, tables in EXPECTED_TABLES.items():
            for table in sorted(tables):
                qualified_name = f"{schema}.{table}"

                count = connection.scalar(text(f"SELECT COUNT(*) FROM {qualified_name}"))

                counts[qualified_name] = count

                print(f"{qualified_name}: {count}")

        print("\nREFERENCE CITIES")

        cities = connection.execute(
            text("SELECT id, name, latitude, longitude FROM reference.cities ORDER BY name")
        ).mappings()

        for city in cities:
            print(f"{city['name']}: {city['latitude']}, {city['longitude']}")

        ready = (
            timezone.upper() == "UTC"
            and counts["reference.cities"] == 10
            and counts["reference.data_sources"] == 5
        )

        print("\nDATABASE READY:", ready)
        print("=" * 70)

    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
