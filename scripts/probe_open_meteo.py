"""Inspect Open-Meteo API connectivity and response quality."""

import argparse
import json
import logging
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
RAW_DIR = PROJECT_ROOT / "data" / "raw"
REPORT_DIR = PROJECT_ROOT / "data" / "reports"

LOGGER = logging.getLogger(__name__)

SOURCE_NAMES = (
    "open_meteo_air_quality",
    "open_meteo_weather_archive",
    "open_meteo_weather_forecast",
)


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML configuration file."""
    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def save_json(path: Path, payload: dict[str, Any]) -> None:
    """Persist a JSON payload using UTF-8 encoding."""
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            payload,
            file,
            indent=2,
            ensure_ascii=False,
        )


def build_request_params(
    source_name: str,
    source: dict[str, Any],
    city: dict[str, Any],
) -> dict[str, Any]:
    """Build source-specific API request parameters."""
    params = {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "hourly": ",".join(source["hourly_variables"]),
        "timezone": "UTC",
    }

    today = datetime.now(UTC).date()

    if source_name == "open_meteo_air_quality":
        params["past_days"] = 3
        params["forecast_days"] = 1

    elif source_name == "open_meteo_weather_archive":
        end_date = today - timedelta(days=10)
        start_date = end_date - timedelta(days=6)

        params["start_date"] = start_date.isoformat()
        params["end_date"] = end_date.isoformat()

    elif source_name == "open_meteo_weather_forecast":
        params["past_days"] = 3
        params["forecast_days"] = 1

    else:
        raise ValueError(f"Unsupported source: {source_name}")

    return params


def inspect_hourly_data(
    payload: dict[str, Any],
    expected_variables: list[str],
) -> dict[str, Any]:
    """Inspect hourly response structure and basic data quality."""
    hourly = payload.get("hourly")

    if not isinstance(hourly, dict):
        raise ValueError("Response does not contain an hourly object.")

    timestamps = hourly.get("time")

    if not isinstance(timestamps, list) or not timestamps:
        raise ValueError("Response contains no hourly timestamps.")

    row_count = len(timestamps)

    parsed_times = pd.to_datetime(
        timestamps,
        format="ISO8601",
        utc=True,
        errors="coerce",
    )

    valid_times = parsed_times.dropna()

    duplicate_count = int(valid_times.duplicated().sum())

    unique_times = valid_times.unique().sort_values()

    if len(unique_times) > 1:
        expected_times = pd.date_range(
            start=unique_times.min(),
            end=unique_times.max(),
            freq="h",
        )

        missing_hours = len(expected_times.difference(unique_times))

        time_deltas = unique_times[1:] - unique_times[:-1]

        irregular_intervals = int((time_deltas != pd.Timedelta(hours=1)).sum())
    else:
        missing_hours = 0
        irregular_intervals = 0

    invalid_timestamps = int(parsed_times.isna().sum())

    chronological = bool(valid_times.is_monotonic_increasing)

    units = payload.get("hourly_units", {})
    variable_reports = {}

    for variable in expected_variables:
        values = hourly.get(variable)

        if not isinstance(values, list):
            variable_reports[variable] = {
                "available": False,
                "unit": units.get(variable),
            }
            continue

        series = pd.Series(values, dtype="object")

        numeric_values = pd.to_numeric(
            series,
            errors="coerce",
        )

        missing_count = int(series.isna().sum())

        invalid_numeric_count = int((series.notna() & numeric_values.isna()).sum())

        valid_numeric = numeric_values.dropna()

        variable_reports[variable] = {
            "available": True,
            "unit": units.get(variable),
            "value_count": len(values),
            "length_matches_timestamps": len(values) == row_count,
            "missing_count": missing_count,
            "missing_percentage": (round(missing_count / len(values) * 100, 2) if values else None),
            "invalid_numeric_count": invalid_numeric_count,
            "min": (float(valid_numeric.min()) if not valid_numeric.empty else None),
            "max": (float(valid_numeric.max()) if not valid_numeric.empty else None),
            "mean": (round(float(valid_numeric.mean()), 3) if not valid_numeric.empty else None),
        }

    schema_valid = all(
        report["available"]
        and report.get("length_matches_timestamps", False)
        and report.get("unit") is not None
        for report in variable_reports.values()
    )

    return {
        "row_count": row_count,
        "first_timestamp": timestamps[0],
        "last_timestamp": timestamps[-1],
        "invalid_timestamps": invalid_timestamps,
        "duplicate_timestamps": duplicate_count,
        "missing_hours": missing_hours,
        "irregular_intervals": irregular_intervals,
        "chronological_order": chronological,
        "schema_valid": schema_valid,
        "variables": variable_reports,
    }


def probe_source(
    client: httpx.Client,
    source_name: str,
    source: dict[str, Any],
    city: dict[str, Any],
    run_id: str,
) -> dict[str, Any]:
    """Request and inspect one Open-Meteo source."""
    params = build_request_params(
        source_name,
        source,
        city,
    )

    report = {
        "source": source_name,
        "data_type": source["data_type"],
        "city": city["name"],
        "endpoint": source["endpoint"],
        "request_params": params,
        "requested_at_utc": datetime.now(UTC).isoformat(),
        "status": "failed",
    }

    LOGGER.info(
        "Probing %s for %s",
        source_name,
        city["name"],
    )

    start = perf_counter()

    try:
        response = client.get(
            source["endpoint"],
            params=params,
        )

        report["http_status"] = response.status_code
        report["response_time_ms"] = round(
            (perf_counter() - start) * 1000,
            2,
        )
        report["response_size_bytes"] = len(response.content)
        report["request_url"] = str(response.url)

        response.raise_for_status()

        payload = response.json()

        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object.")

        raw_path = RAW_DIR / f"{run_id}_{city['id']}_{source_name}.json"

        save_json(raw_path, payload)

        report["raw_file"] = str(raw_path.relative_to(PROJECT_ROOT))

        report["response_metadata"] = {
            "latitude": payload.get("latitude"),
            "longitude": payload.get("longitude"),
            "elevation": payload.get("elevation"),
            "timezone": payload.get("timezone"),
            "utc_offset_seconds": payload.get("utc_offset_seconds"),
            "generationtime_ms": payload.get("generationtime_ms"),
        }

        inspection = inspect_hourly_data(
            payload,
            source["hourly_variables"],
        )

        report["inspection"] = inspection

        quality_ok = (
            inspection["schema_valid"]
            and inspection["invalid_timestamps"] == 0
            and inspection["duplicate_timestamps"] == 0
            and inspection["missing_hours"] == 0
            and inspection["irregular_intervals"] == 0
            and inspection["chronological_order"]
            and payload.get("utc_offset_seconds") == 0
            and all(
                variable.get("missing_count") == 0 and variable.get("invalid_numeric_count") == 0
                for variable in inspection["variables"].values()
            )
        )

        report["status"] = "success" if quality_ok else "quality_warning"

    except httpx.HTTPStatusError as error:
        report["error"] = str(error)
        report["error_response"] = error.response.text[:1000]

    except (httpx.RequestError, ValueError, OSError) as error:
        report["error"] = str(error)

    return report


def print_report(report: dict[str, Any]) -> None:
    """Print a human-readable source discovery report."""
    print("\n" + "=" * 80)
    print(f"SOURCE: {report['source']}")
    print(f"CITY: {report['city']}")
    print(f"DATA TYPE: {report['data_type']}")
    print(f"STATUS: {report['status'].upper()}")
    print(f"HTTP STATUS: {report.get('http_status', 'N/A')}")
    print(f"RESPONSE TIME: {report.get('response_time_ms', 'N/A')} ms")

    if report["status"] == "failed":
        print(f"ERROR: {report.get('error', 'Unknown error')}")

        if "error_response" in report:
            print(f"RESPONSE: {report['error_response']}")

        return

    metadata = report["response_metadata"]
    inspection = report["inspection"]

    print(f"RETURNED COORDINATES: {metadata['latitude']}, {metadata['longitude']}")
    print(f"TIMEZONE: {metadata['timezone']}")
    print(f"UTC OFFSET: {metadata['utc_offset_seconds']}")
    print(f"HOURLY RECORDS: {inspection['row_count']}")
    print(f"FIRST TIMESTAMP: {inspection['first_timestamp']}")
    print(f"LAST TIMESTAMP: {inspection['last_timestamp']}")
    print(f"DUPLICATE TIMESTAMPS: {inspection['duplicate_timestamps']}")
    print(f"INVALID TIMESTAMPS: {inspection['invalid_timestamps']}")
    print(f"MISSING HOURS: {inspection['missing_hours']}")
    print(f"IRREGULAR INTERVALS: {inspection['irregular_intervals']}")
    print(f"CHRONOLOGICAL ORDER: {inspection['chronological_order']}")
    print(f"SCHEMA VALID: {inspection['schema_valid']}")

    print("\nVARIABLE INSPECTION")
    print("-" * 80)

    for name, variable in inspection["variables"].items():
        if not variable["available"]:
            print(f"{name}: NOT AVAILABLE")
            continue

        print(
            f"{name}: "
            f"unit={variable['unit']}, "
            f"count={variable['value_count']}, "
            f"missing={variable['missing_count']}, "
            f"invalid={variable['invalid_numeric_count']}, "
            f"min={variable['min']}, "
            f"max={variable['max']}, "
            f"mean={variable['mean']}"
        )

    print(f"\nRAW FILE: {report['raw_file']}")


def main() -> int:
    """Run the Open-Meteo discovery workflow."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    cities_config = load_yaml(CONFIG_DIR / "cities.yaml")
    sources_config = load_yaml(CONFIG_DIR / "sources.yaml")

    cities = {city["id"]: city for city in cities_config["cities"]}

    parser = argparse.ArgumentParser(description="Inspect Open-Meteo data sources.")

    parser.add_argument(
        "--city",
        choices=sorted(cities),
        default="sarajevo",
        help="City to inspect (default: sarajevo).",
    )

    args = parser.parse_args()

    city = cities[args.city]
    sources = sources_config["sources"]

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    reports = []

    with httpx.Client(
        timeout=httpx.Timeout(30.0),
        headers={"User-Agent": "AirSense-BiH/0.1.0"},
    ) as client:
        for source_name in SOURCE_NAMES:
            source = sources[source_name]

            if not source["enabled"]:
                continue

            report = probe_source(
                client,
                source_name,
                source,
                city,
                run_id,
            )

            reports.append(report)
            print_report(report)

    successful = sum(report["status"] == "success" for report in reports)

    warnings = sum(report["status"] == "quality_warning" for report in reports)

    failed = sum(report["status"] == "failed" for report in reports)

    summary = {
        "run_id": run_id,
        "city": city["name"],
        "total_sources": len(reports),
        "successful_sources": successful,
        "sources_with_warnings": warnings,
        "failed_sources": failed,
        "reports": reports,
    }

    report_path = REPORT_DIR / f"{run_id}_{city['id']}_discovery.json"

    save_json(report_path, summary)

    print("\n" + "=" * 80)
    print("DISCOVERY SUMMARY")
    print("=" * 80)
    print(f"City: {city['name']}")
    print(f"Total sources: {len(reports)}")
    print(f"Successful sources: {successful}")
    print(f"Sources with warnings: {warnings}")
    print(f"Failed sources: {failed}")
    print(f"Report: {report_path.relative_to(PROJECT_ROOT)}")

    return 1 if failed or not reports else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
