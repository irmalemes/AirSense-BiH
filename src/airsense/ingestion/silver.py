"""Transactional batch upserts for validated hourly records."""

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from airsense.db.models import AirQualityHourly, WeatherHourly
from airsense.db.session import session_scope
from airsense.transformation.hourly import (
    AIR_QUALITY_SOURCE,
    WEATHER_SOURCE,
)

SOURCE_MODELS = {
    AIR_QUALITY_SOURCE: AirQualityHourly,
    WEATHER_SOURCE: WeatherHourly,
}

PRIMARY_KEY_COLUMNS = (
    "city_id",
    "source_id",
    "timestamp_utc",
)


def upsert_hourly(
    source_id: str,
    rows: list[dict],
    batch_size: int = 500,
) -> int:
    """Insert or update validated records in one transaction."""
    if source_id not in SOURCE_MODELS:
        raise ValueError(f"Unsupported source: {source_id}")

    if batch_size < 1:
        raise ValueError("Batch size must be positive.")

    if not rows:
        return 0

    model = SOURCE_MODELS[source_id]

    with session_scope() as session:
        for offset in range(0, len(rows), batch_size):
            batch = rows[offset : offset + batch_size]

            statement = insert(model).values(batch)

            update_values = {
                key: getattr(statement.excluded, key)
                for key in batch[0]
                if key not in PRIMARY_KEY_COLUMNS
            }

            update_values["updated_at"] = func.now()

            statement = statement.on_conflict_do_update(
                index_elements=list(PRIMARY_KEY_COLUMNS),
                set_=update_values,
            )

            session.execute(statement)

    return len(rows)
