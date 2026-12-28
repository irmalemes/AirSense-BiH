"""Prefect orchestration for historical environmental ingestion."""

from datetime import date
from pathlib import Path
from time import sleep

import yaml
from prefect import flow, get_run_logger, task
from prefect.runtime import flow_run
from scripts.plan_historical_backfill import (
    generate_monthly_chunks,
)
from sqlalchemy import func, select

from airsense.db.models import AirQualityHourly, WeatherHourly
from airsense.db.session import session_scope
from airsense.ingestion.bronze import store_raw_response
from airsense.ingestion.client import fetch_json
from airsense.ingestion.silver import upsert_hourly
from airsense.monitoring.runs import finish_run, start_run
from airsense.transformation.hourly import (
    AIR_QUALITY_SOURCE,
    WEATHER_SOURCE,
    DataQualityError,
    transform_hourly,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]

HISTORICAL_SOURCES = (
    AIR_QUALITY_SOURCE,
    WEATHER_SOURCE,
)

MODELS = {
    AIR_QUALITY_SOURCE: AirQualityHourly,
    WEATHER_SOURCE: WeatherHourly,
}


def load_config(filename: str) -> dict:
    """Load a YAML configuration file."""
    path = PROJECT_ROOT / "configs" / filename

    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def build_params(
    source_id: str,
    source: dict,
    city: dict,
    start_date: str,
    end_date: str,
) -> dict:
    """Build explicit historical API request parameters."""
    params = {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "hourly": ",".join(source["hourly_variables"]),
        "start_date": start_date,
        "end_date": end_date,
        "timezone": "UTC",
    }

    if source_id == AIR_QUALITY_SOURCE:
        params["domains"] = "cams_europe"

    elif source_id == WEATHER_SOURCE:
        params.update(
            {
                "models": "era5",
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "precipitation_unit": "mm",
            }
        )

    else:
        raise ValueError(f"Unsupported source: {source_id}")

    return params


def expected_hours(
    start_date: str,
    end_date: str,
) -> int:
    """Calculate the inclusive number of UTC hours."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    if end < start:
        raise ValueError("Invalid historical date range.")

    return ((end - start).days + 1) * 24


def chunk_is_loaded(
    source_id: str,
    city_id: str,
    start_date: str,
    end_date: str,
) -> bool:
    """Check whether a chunk already has complete Silver coverage."""
    from datetime import UTC, datetime, timedelta

    model = MODELS[source_id]

    start = datetime.fromisoformat(start_date).replace(tzinfo=UTC)

    end = datetime.fromisoformat(end_date).replace(tzinfo=UTC) + timedelta(days=1)

    with session_scope() as session:
        count = session.scalar(
            select(func.count())
            .select_from(model)
            .where(
                model.source_id == source_id,
                model.city_id == city_id,
                model.timestamp_utc >= start,
                model.timestamp_utc < end,
            )
        )

    return count == expected_hours(
        start_date,
        end_date,
    )


@task(
    name="ingest-historical-chunk",
    persist_result=False,
)
def ingest_chunk(
    source_id: str,
    source: dict,
    city: dict,
    start_date: str,
    end_date: str,
    force: bool = False,
    request_interval: float = 5.0,
) -> dict:
    """Execute a complete Bronze-to-Silver ingestion task."""
    logger = get_run_logger()

    city_id = city["id"]

    details = {
        "city_id": city_id,
        "source_id": source_id,
        "start_date": start_date,
        "end_date": end_date,
    }

    if not force and chunk_is_loaded(
        source_id,
        city_id,
        start_date,
        end_date,
    ):
        logger.info(
            "Skipping completed chunk: %s",
            details,
        )

        return {
            **details,
            "status": "skipped",
            "rows_loaded": 0,
        }

    run_id = start_run(
        flow_name="historical_chunk",
        details=details,
        external_run_id=str(flow_run.id),
    )

    received = 0
    raw_id = None

    try:
        params = build_params(
            source_id,
            source,
            city,
            start_date,
            end_date,
        )

        try:
            response = fetch_json(
                source["endpoint"],
                params,
                timeout=60,
            )
        finally:
            sleep(request_interval)

        raw_id = store_raw_response(
            source_id=source_id,
            city_id=city_id,
            start_date=start_date,
            end_date=end_date,
            endpoint=source["endpoint"],
            params=params,
            response=response,
        )

        payload = response["payload"]

        received = len(payload.get("hourly", {}).get("time", []))

        rows, quality = transform_hourly(
            payload=payload,
            source_id=source_id,
            city_id=city_id,
            start_date=start_date,
            end_date=end_date,
            raw_response_id=raw_id,
        )

        loaded = upsert_hourly(
            source_id,
            rows,
        )

    except DataQualityError as exc:
        finish_run(
            run_id,
            status="failed",
            rows_received=received,
            rows_rejected=received,
            details={
                "raw_response_id": raw_id,
                "quality": exc.quality,
            },
            error_message=str(exc),
        )

        raise

    except Exception as exc:
        finish_run(
            run_id,
            status="failed",
            rows_received=received,
            details={
                "raw_response_id": raw_id,
            },
            error_message=type(exc).__name__,
        )

        raise

    finish_run(
        run_id,
        status="success",
        rows_received=received,
        rows_loaded=loaded,
        details={
            "raw_response_id": raw_id,
            "quality": quality,
        },
    )

    logger.info(
        "Loaded %s records for %s / %s",
        loaded,
        city_id,
        source_id,
    )

    return {
        **details,
        "status": "success",
        "rows_loaded": loaded,
    }


@flow(
    name="airsense-historical-backfill",
    log_prints=True,
    persist_result=False,
)
def historical_backfill(
    start_date: str = "2024-01-01",
    end_date: str = "2025-12-31",
    city_id: str | None = None,
    force: bool = False,
) -> dict:
    """Load historical air quality and weather data."""
    logger = get_run_logger()

    expected_hours(start_date, end_date)

    cities = load_config("cities.yaml")["cities"]
    sources = load_config("sources.yaml")["sources"]

    if city_id is not None:
        cities = [city for city in cities if city["id"] == city_id]

    if not cities:
        raise ValueError("No matching configured cities.")

    chunks = generate_monthly_chunks(
        start_date,
        end_date,
    )

    results = []
    failed = []

    for city in cities:
        for source_id in HISTORICAL_SOURCES:
            source = sources[source_id]

            if not source["enabled"]:
                raise ValueError(f"Historical source disabled: {source_id}")

            for chunk in chunks:
                if isinstance(chunk, dict):
                    chunk_start = chunk["start_date"]
                    chunk_end = chunk["end_date"]
                else:
                    chunk_start, chunk_end = chunk

                chunk_start = str(chunk_start)
                chunk_end = str(chunk_end)

                try:
                    result = ingest_chunk(
                        source_id=source_id,
                        source=source,
                        city=city,
                        start_date=chunk_start,
                        end_date=chunk_end,
                        force=force,
                    )

                    results.append(result)

                except Exception as exc:
                    failed.append(
                        {
                            "city_id": city["id"],
                            "source_id": source_id,
                            "start_date": chunk_start,
                            "end_date": chunk_end,
                            "error": type(exc).__name__,
                        }
                    )

                    logger.error(
                        "Chunk failed: %s",
                        failed[-1],
                    )

                    # Stop after a failed chunk to avoid
                    # repeatedly calling an unavailable API.
                    break

            if failed:
                break

        if failed:
            break

    summary = {
        "planned_chunks": (len(cities) * len(HISTORICAL_SOURCES) * len(chunks)),
        "successful_chunks": sum(item["status"] == "success" for item in results),
        "skipped_chunks": sum(item["status"] == "skipped" for item in results),
        "failed_chunks": len(failed),
        "rows_loaded": sum(item["rows_loaded"] for item in results),
        "failures": failed,
    }

    print("\nBACKFILL SUMMARY")

    for key, value in summary.items():
        print(f"{key}: {value}")

    if failed:
        raise RuntimeError("Backfill stopped. Completed chunks are preserved.")

    return summary
