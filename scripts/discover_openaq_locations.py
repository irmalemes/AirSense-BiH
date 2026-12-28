"""Discover OpenAQ monitoring locations in Bosnia and Herzegovina."""

import json
import logging
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from time import sleep
from typing import Any

import httpx
import pandas as pd
from scripts.probe_openaq import (
    COUNTRY_CODE,
    COUNTRY_ID,
    Settings,
    load_yaml,
    probe_endpoint,
    save_json,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "openaq"

LOGGER = logging.getLogger(__name__)

PAGE_SIZE = 100
MAX_PAGES = 100
REQUEST_INTERVAL_SECONDS = 2

TARGET_PARAMETERS = {
    "pm25",
    "pm10",
    "no2",
    "so2",
    "co",
    "o3",
}


def load_raw_response(
    report: dict[str, Any],
) -> dict[str, Any]:
    """Load a previously preserved OpenAQ response."""
    path = PROJECT_ROOT / report["raw_file"]

    with path.open(encoding="utf-8") as file:
        return json.load(file)


def discover_locations(
    client: httpx.Client,
    run_id: str,
    page_size: int = PAGE_SIZE,
    max_pages: int = MAX_PAGES,
    request_interval: float = REQUEST_INTERVAL_SECONDS,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, Any],
]:
    """Retrieve paginated OpenAQ locations."""
    if not 1 <= page_size <= 1000:
        raise ValueError("Invalid page size.")

    if max_pages < 1:
        raise ValueError("Maximum pages must be positive.")

    if request_interval < 0:
        raise ValueError("Request interval cannot be negative.")

    locations = []
    reports = []
    seen_ids = set()
    duplicate_ids = set()
    seen_pages = set()

    pagination_complete = False
    stop_reason = "maximum_pages_reached"

    for page in range(1, max_pages + 1):
        report = probe_endpoint(
            client=client,
            name=f"locations_page_{page:04d}",
            endpoint="/locations",
            params={
                "countries_id": COUNTRY_ID,
                "limit": page_size,
                "page": page,
            },
            run_id=run_id,
        )

        reports.append(report)

        if report["status"] != "success":
            stop_reason = "request_failed_or_invalid"
            break

        payload = load_raw_response(report)
        results = payload["results"]
        metadata = payload["meta"]

        LOGGER.info(
            "Page %s returned %s locations; found=%s",
            page,
            len(results),
            metadata.get("found"),
        )

        if metadata.get("page") != page:
            stop_reason = "unexpected_page_number"
            break

        if metadata.get("limit") != page_size:
            stop_reason = "unexpected_page_limit"
            break

        if len(results) > page_size:
            stop_reason = "unexpected_page_size"
            break

        if not results:
            pagination_complete = True
            stop_reason = "empty_page"
            break

        page_ids = [location.get("id") for location in results]

        if any(type(location_id) is not int or location_id <= 0 for location_id in page_ids):
            stop_reason = "invalid_location_identifier"
            break

        page_signature = tuple(sorted(page_ids))

        if page_signature in seen_pages:
            duplicate_ids.update(page_ids)
            stop_reason = "repeated_page"
            break

        seen_pages.add(page_signature)

        for location in results:
            location_id = location["id"]

            if location_id in seen_ids:
                duplicate_ids.add(location_id)
                continue

            seen_ids.add(location_id)
            locations.append(location)

        if len(results) < page_size:
            pagination_complete = True
            stop_reason = "last_partial_page"
            break

        if page < max_pages:
            sleep(request_interval)

    pagination = {
        "pagination_complete": pagination_complete,
        "stop_reason": stop_reason,
        "page_size": page_size,
        "pages_requested": len(reports),
        "successful_pages": sum(report["status"] == "success" for report in reports),
        "unique_locations": len(locations),
        "duplicate_location_ids": sorted(duplicate_ids),
        "duplicate_location_count": len(duplicate_ids),
    }

    return locations, reports, pagination


def as_mapping(value: Any) -> dict[str, Any]:
    """Return a dictionary or an empty mapping."""
    return value if isinstance(value, dict) else {}


def extract_datetime(value: Any) -> str | None:
    """Extract a UTC datetime from OpenAQ metadata."""
    if isinstance(value, str):
        return value

    if isinstance(value, dict):
        return value.get("utc")

    return None


def extract_location_rows(
    locations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Normalize location-level metadata."""
    rows = []

    for location in locations:
        country = as_mapping(location.get("country"))
        coordinates = as_mapping(location.get("coordinates"))
        provider = as_mapping(location.get("provider"))
        owner = as_mapping(location.get("owner"))

        sensors = location.get("sensors")

        if not isinstance(sensors, list):
            sensors = []

        parameters = set()

        for sensor in sensors:
            if not isinstance(sensor, dict):
                continue

            parameter = as_mapping(sensor.get("parameter"))

            name = parameter.get("name")

            if isinstance(name, str):
                parameters.add(name)

        target_parameters = parameters & TARGET_PARAMETERS

        rows.append(
            {
                "location_id": location["id"],
                "location_name": location.get("name"),
                "locality": location.get("locality"),
                "country_id": country.get("id"),
                "country_code": country.get("code"),
                "country_name": country.get("name"),
                "latitude": coordinates.get("latitude"),
                "longitude": coordinates.get("longitude"),
                "timezone": location.get("timezone"),
                "is_mobile": location.get("isMobile"),
                "is_monitor": location.get("isMonitor"),
                "provider_id": provider.get("id"),
                "provider_name": provider.get("name"),
                "owner_id": owner.get("id"),
                "owner_name": owner.get("name"),
                "datetime_first_utc": extract_datetime(location.get("datetimeFirst")),
                "datetime_last_utc": extract_datetime(location.get("datetimeLast")),
                "sensor_metadata_available": isinstance(location.get("sensors"), list),
                "sensor_count": len(sensors),
                "parameters": sorted(parameters),
                "target_parameters": sorted(target_parameters),
                "target_parameter_count": len(target_parameters),
            }
        )

    return rows


def extract_sensor_rows(
    locations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Normalize embedded sensor metadata."""
    rows = []

    for location in locations:
        sensors = location.get("sensors")

        if not isinstance(sensors, list):
            continue

        for sensor in sensors:
            if not isinstance(sensor, dict):
                continue

            parameter = as_mapping(sensor.get("parameter"))

            parameter_name = parameter.get("name")

            rows.append(
                {
                    "location_id": location["id"],
                    "location_name": location.get("name"),
                    "sensor_id": sensor.get("id"),
                    "sensor_name": sensor.get("name"),
                    "parameter_id": parameter.get("id"),
                    "parameter_name": parameter_name,
                    "parameter_display_name": parameter.get("displayName"),
                    "units": parameter.get("units"),
                    "is_target_parameter": (parameter_name in TARGET_PARAMETERS),
                }
            )

    return rows


def valid_coordinates(
    latitude: Any,
    longitude: Any,
) -> bool:
    """Validate geographic coordinate ranges."""
    return (
        type(latitude) in (int, float)
        and type(longitude) in (int, float)
        and -90 <= latitude <= 90
        and -180 <= longitude <= 180
    )


def build_summary(
    location_rows: list[dict[str, Any]],
    sensor_rows: list[dict[str, Any]],
    reports: list[dict[str, Any]],
    pagination: dict[str, Any],
    run_id: str,
) -> dict[str, Any]:
    """Summarize discovered locations and sensors."""
    location_ids = [row["location_id"] for row in location_rows]

    sensor_ids = [
        row["sensor_id"]
        for row in sensor_rows
        if type(row["sensor_id"]) is int and row["sensor_id"] > 0
    ]

    sensor_counts = Counter(sensor_ids)

    duplicate_sensor_ids = sorted(
        sensor_id for sensor_id, count in sensor_counts.items() if count > 1
    )

    invalid_sensor_ids = len(sensor_rows) - len(sensor_ids)

    country_mismatches = sum(
        row["country_code"] != COUNTRY_CODE or row["country_id"] != COUNTRY_ID
        for row in location_rows
    )

    invalid_coordinates = sum(
        not valid_coordinates(
            row["latitude"],
            row["longitude"],
        )
        for row in location_rows
    )

    providers = Counter(row["provider_name"] or "Unknown" for row in location_rows)

    parameters = Counter(row["parameter_name"] or "Unknown" for row in sensor_rows)

    target_sensor_counts = Counter(
        row["parameter_name"] for row in sensor_rows if row["is_target_parameter"]
    )

    target_location_counts = {
        parameter: sum(parameter in row["target_parameters"] for row in location_rows)
        for parameter in sorted(TARGET_PARAMETERS)
    }

    discovery_complete = (
        pagination["pagination_complete"]
        and pagination["duplicate_location_count"] == 0
        and country_mismatches == 0
        and len(location_ids) == len(set(location_ids))
    )

    return {
        "run_id": run_id,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "provider": "OpenAQ",
        "country_id": COUNTRY_ID,
        "country_code": COUNTRY_CODE,
        "discovery_complete": discovery_complete,
        "pagination": pagination,
        "total_locations": len(location_rows),
        "unique_location_ids": len(set(location_ids)),
        "stationary_locations": sum(row["is_mobile"] is False for row in location_rows),
        "mobile_locations": sum(row["is_mobile"] is True for row in location_rows),
        "unknown_mobility_locations": sum(row["is_mobile"] is None for row in location_rows),
        "monitor_locations": sum(row["is_monitor"] is True for row in location_rows),
        "locations_with_valid_coordinates": (len(location_rows) - invalid_coordinates),
        "locations_with_invalid_coordinates": (invalid_coordinates),
        "country_mismatches": country_mismatches,
        "locations_with_sensor_metadata": sum(
            row["sensor_metadata_available"] for row in location_rows
        ),
        "locations_with_target_parameters": sum(
            row["target_parameter_count"] > 0 for row in location_rows
        ),
        "locations_with_all_target_parameters": sum(
            row["target_parameter_count"] == len(TARGET_PARAMETERS) for row in location_rows
        ),
        "total_embedded_sensors": len(sensor_rows),
        "unique_sensor_ids": len(set(sensor_ids)),
        "invalid_sensor_identifiers": invalid_sensor_ids,
        "duplicate_sensor_ids": duplicate_sensor_ids,
        "provider_location_counts": dict(sorted(providers.items())),
        "parameter_sensor_counts": dict(sorted(parameters.items())),
        "target_parameter_sensor_counts": dict(sorted(target_sensor_counts.items())),
        "target_parameter_location_counts": (target_location_counts),
        "historical_measurements_verified": False,
        "reports": reports,
    }


def save_outputs(
    locations: list[dict[str, Any]],
    location_rows: list[dict[str, Any]],
    sensor_rows: list[dict[str, Any]],
    summary: dict[str, Any],
) -> None:
    """Save raw inventory and normalized discovery outputs."""
    REPORT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    run_id = summary["run_id"]

    inventory_path = REPORT_DIR / f"{run_id}_locations_inventory.json"

    locations_path = REPORT_DIR / f"{run_id}_locations.csv"

    sensors_path = REPORT_DIR / f"{run_id}_sensors.csv"

    summary_path = REPORT_DIR / f"{run_id}_station_discovery.json"

    save_json(inventory_path, locations)
    save_json(summary_path, summary)

    location_frame = pd.DataFrame(location_rows)

    if not location_frame.empty:
        for column in (
            "parameters",
            "target_parameters",
        ):
            location_frame[column] = location_frame[column].apply(",".join)

    location_frame.to_csv(
        locations_path,
        index=False,
        encoding="utf-8-sig",
    )

    pd.DataFrame(sensor_rows).to_csv(
        sensors_path,
        index=False,
        encoding="utf-8-sig",
    )

    for path in (
        inventory_path,
        locations_path,
        sensors_path,
        summary_path,
    ):
        print(f"Saved: {path.relative_to(PROJECT_ROOT)}")


def print_summary(
    summary: dict[str, Any],
) -> None:
    """Print the station discovery summary."""
    print("\n" + "=" * 72)
    print("AIRSENSE BIH - OPENAQ STATION DISCOVERY")
    print("=" * 72)

    for key, value in summary.items():
        if key == "reports":
            continue

        if isinstance(value, dict):
            print(f"\n{key.upper()}")

            for name, metric in value.items():
                print(f"  {name}: {metric}")

        else:
            print(f"{key}: {value}")


def main() -> int:
    """Execute the OpenAQ location inventory workflow."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    settings = Settings()

    api_key = settings.openaq_api_key.get_secret_value().strip()

    if not api_key:
        print(
            "OpenAQ API key is not configured.",
            file=sys.stderr,
        )

        return 1

    sources = load_yaml(CONFIG_DIR / "sources.yaml")["sources"]

    base_url = sources["openaq"]["endpoint"].rstrip("/")

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    with httpx.Client(
        base_url=base_url,
        timeout=settings.http_timeout_seconds,
        headers={
            "X-API-Key": api_key,
            "Accept": "application/json",
            "User-Agent": "AirSense-BiH/0.1.0",
        },
    ) as client:
        locations, reports, pagination = discover_locations(client, run_id)

    location_rows = extract_location_rows(locations)
    sensor_rows = extract_sensor_rows(locations)

    summary = build_summary(
        location_rows,
        sensor_rows,
        reports,
        pagination,
        run_id,
    )

    save_outputs(
        locations,
        location_rows,
        sensor_rows,
        summary,
    )

    print_summary(summary)

    return 0 if summary["discovery_complete"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
