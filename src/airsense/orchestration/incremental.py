"""Incremental ingestion and historical gap detection."""

from datetime import UTC, date, datetime, timedelta

from prefect import flow, get_run_logger
from sqlalchemy import select

from airsense.db.session import session_scope
from airsense.orchestration.historical import (
    HISTORICAL_SOURCES,
    MODELS,
    ingest_chunk,
    load_config,
)


def stable_end_date(lag_days: int = 10) -> date:
    """Return a conservative historical ingestion cutoff."""
    if lag_days < 1:
        raise ValueError("Availability lag must be positive.")

    return datetime.now(UTC).date() - timedelta(days=lag_days)


def find_missing_dates(
    timestamps: list[datetime],
    start_date: date,
    end_date: date,
) -> list[date]:
    """Identify dates without complete UTC hourly coverage."""
    if end_date < start_date:
        raise ValueError("Invalid date range.")

    existing = set()

    for timestamp in timestamps:
        if timestamp.tzinfo is None:
            raise ValueError("Expected timezone-aware timestamps.")

        existing.add(timestamp.astimezone(UTC))

    missing = []
    current = start_date

    while current <= end_date:
        midnight = datetime.combine(
            current,
            datetime.min.time(),
            tzinfo=UTC,
        )

        expected = {midnight + timedelta(hours=hour) for hour in range(24)}

        if not expected.issubset(existing):
            missing.append(current)

        current += timedelta(days=1)

    return missing


def group_missing_dates(
    dates: list[date],
    max_chunk_days: int = 31,
) -> list[tuple[str, str]]:
    """Group consecutive missing dates into bounded chunks."""
    if max_chunk_days < 1:
        raise ValueError("Maximum chunk length must be positive.")

    ordered = sorted(set(dates))

    if not ordered:
        return []

    chunks = []
    start = ordered[0]
    previous = start

    for current in ordered[1:]:
        consecutive = current == previous + timedelta(days=1)

        within_limit = (current - start).days < max_chunk_days

        if consecutive and within_limit:
            previous = current
            continue

        chunks.append((start.isoformat(), previous.isoformat()))

        start = current
        previous = current

    chunks.append((start.isoformat(), previous.isoformat()))

    return chunks


def get_missing_dates(
    source_id: str,
    city_id: str,
    start_date: date,
    end_date: date,
) -> list[date]:
    """Read existing Silver timestamps and identify gaps."""
    model = MODELS[source_id]

    start = datetime.combine(
        start_date,
        datetime.min.time(),
        tzinfo=UTC,
    )

    end = datetime.combine(
        end_date + timedelta(days=1),
        datetime.min.time(),
        tzinfo=UTC,
    )

    with session_scope() as session:
        timestamps = list(
            session.scalars(
                select(model.timestamp_utc).where(
                    model.city_id == city_id,
                    model.source_id == source_id,
                    model.timestamp_utc >= start,
                    model.timestamp_utc < end,
                )
            )
        )

    return find_missing_dates(
        timestamps,
        start_date,
        end_date,
    )


def build_incremental_plan(
    start_date: str,
    end_date: str,
    city_id: str | None = None,
) -> list[dict]:
    """Create ingestion tasks for incomplete historical periods."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    if end < start:
        raise ValueError("Invalid date range.")

    cities = load_config("cities.yaml")["cities"]
    sources = load_config("sources.yaml")["sources"]

    if city_id is not None:
        cities = [city for city in cities if city["id"] == city_id]

    if not cities:
        raise ValueError("No matching configured cities.")

    plan = []

    for city in cities:
        for source_id in HISTORICAL_SOURCES:
            source = sources[source_id]

            if not source["enabled"]:
                continue

            missing = get_missing_dates(
                source_id,
                city["id"],
                start,
                end,
            )

            for chunk_start, chunk_end in group_missing_dates(missing):
                plan.append(
                    {
                        "city": city,
                        "source_id": source_id,
                        "source": source,
                        "start_date": chunk_start,
                        "end_date": chunk_end,
                    }
                )

    return plan


@flow(
    name="airsense-incremental-ingestion",
    log_prints=True,
    persist_result=False,
)
def incremental_ingestion(
    start_date: str = "2026-01-01",
    end_date: str | None = None,
    city_id: str | None = None,
    lag_days: int = 10,
    dry_run: bool = False,
) -> dict:
    """Fill historical gaps and append available new records."""
    logger = get_run_logger()

    cutoff = stable_end_date(lag_days)

    end = date.fromisoformat(end_date) if end_date is not None else cutoff

    if end > cutoff:
        raise ValueError(f"End date exceeds conservative cutoff: {cutoff}")

    plan = build_incremental_plan(
        start_date,
        end.isoformat(),
        city_id,
    )

    summary = {
        "start_date": start_date,
        "end_date": end.isoformat(),
        "planned_chunks": len(plan),
        "successful_chunks": 0,
        "skipped_chunks": 0,
        "failed_chunks": 0,
        "rows_loaded": 0,
        "dry_run": dry_run,
    }

    for item in plan:
        logger.info(
            "Planned: %s | %s | %s to %s",
            item["city"]["id"],
            item["source_id"],
            item["start_date"],
            item["end_date"],
        )

        if dry_run:
            continue

        try:
            result = ingest_chunk(
                source_id=item["source_id"],
                source=item["source"],
                city=item["city"],
                start_date=item["start_date"],
                end_date=item["end_date"],
                force=True,
            )

        except Exception:
            summary["failed_chunks"] += 1

            logger.error(
                "Incremental ingestion stopped: %s",
                summary,
            )

            raise

        if result["status"] == "success":
            summary["successful_chunks"] += 1

        elif result["status"] == "skipped":
            summary["skipped_chunks"] += 1

        summary["rows_loaded"] += result["rows_loaded"]

    print("\nINCREMENTAL INGESTION SUMMARY")

    for key, value in summary.items():
        print(f"{key}: {value}")

    return summary
