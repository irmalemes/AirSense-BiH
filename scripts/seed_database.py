"""Seed reference tables from project configuration."""

from pathlib import Path

import yaml
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from airsense.db.models import City, DataSource
from airsense.db.session import session_scope

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_yaml(filename: str) -> dict:
    """Read a project configuration file."""
    path = PROJECT_ROOT / "configs" / filename

    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def seed_cities(session) -> int:
    """Insert or update configured cities."""
    config = load_yaml("cities.yaml")
    country = config["country"]

    rows = [
        {
            "id": city["id"],
            "name": city["name"],
            "country_code": country["code"],
            "latitude": city["latitude"],
            "longitude": city["longitude"],
            "timezone": country["timezone"],
        }
        for city in config["cities"]
    ]

    statement = insert(City).values(rows)

    statement = statement.on_conflict_do_update(
        index_elements=["id"],
        set_={
            "name": statement.excluded.name,
            "country_code": statement.excluded.country_code,
            "latitude": statement.excluded.latitude,
            "longitude": statement.excluded.longitude,
            "timezone": statement.excluded.timezone,
        },
    )

    session.execute(statement)

    return len(rows)


def seed_sources(session) -> int:
    """Insert or update configured data sources."""
    config = load_yaml("sources.yaml")

    rows = [
        {
            "id": source_id,
            "provider": source["provider"],
            "upstream_provider": source.get("upstream_provider"),
            "data_type": source["data_type"],
            "endpoint": source.get("endpoint"),
            "enabled": source["enabled"],
        }
        for source_id, source in config["sources"].items()
    ]

    statement = insert(DataSource).values(rows)

    statement = statement.on_conflict_do_update(
        index_elements=["id"],
        set_={
            "provider": statement.excluded.provider,
            "upstream_provider": statement.excluded.upstream_provider,
            "data_type": statement.excluded.data_type,
            "endpoint": statement.excluded.endpoint,
            "enabled": statement.excluded.enabled,
        },
    )

    session.execute(statement)

    return len(rows)


def main() -> int:
    """Initialize reference metadata."""
    with session_scope() as session:
        cities_processed = seed_cities(session)
        sources_processed = seed_sources(session)

        city_count = session.scalar(select(func.count()).select_from(City))

        source_count = session.scalar(select(func.count()).select_from(DataSource))

    print("DATABASE SEEDING COMPLETED")
    print(f"Cities processed: {cities_processed}")
    print(f"Sources processed: {sources_processed}")
    print(f"Total database cities: {city_count}")
    print(f"Total database sources: {source_count}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
