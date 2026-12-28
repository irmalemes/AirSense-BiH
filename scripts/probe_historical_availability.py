"""Probe historical air quality and weather data availability."""

import argparse
import json
import logging
import math
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
import pandas as pd
import yaml

if __package__:
    from .probe_open_meteo import inspect_hourly_data
else:
    from probe_open_meteo import inspect_hourly_data

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "historical"
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "historical"

LOGGER = logging.getLogger(__name__)

HISTORICAL_SOURCES = (
    "open_meteo_air_quality",
    "open_meteo_weather_archive",
)

PROBE_PERIODS = (
    ("2024-01-01", "2024-01-07"),
    ("2024-02-28", "2024-03-01"),
    ("2024-07-01", "2024-07-07"),
    ("2025-12-25", "2025-12-31"),
)

EXPECTED_UNITS = {
    "pm2_5": "μg/m³",
    "pm10": "μg/m³",
    "nitrogen_dioxide": "μg/m³",
    "sulphur_dioxide": "μg/m³",
    "carbon_monoxide": "μg/m³",
    "ozone": "μg/m³",
    "temperature_2m": "°C",
    "relative_humidity_2m": "%",
    "wind_speed_10m": "km/h",
    "wind_direction_10m": "°",
    "precipitation": "mm",
    "surface_pressure": "hPa",
}


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML configuration file."""
    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def save_json(path: Path, payload: dict[str, Any]) -> None:
    """Save a structured JSON document."""
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            payload,
            file,
            indent=2,
            ensure_ascii=False,
        )


def calculate_expected_hours(
    start_date: str,
    end_date: str,
) -> int:
    """Calculate inclusive hourly coverage for a date range."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    if end < start:
        raise ValueError("End date cannot precede start date.")

    return ((end - start).days + 1) * 24


def build_expected_timestamps(
    start_date: str,
    end_date: str,
) -> pd.DatetimeIndex:
    """Build the exact expected hourly UTC timestamp sequence."""
    expected_hours = calculate_expected_hours(
        start_date,
        end_date,
    )

    return pd.date_range(
        start=start_date,
        periods=expected_hours,
        freq="h",
        tz="UTC",
    )


def build_historical_params(
    source_name: str,
    source: dict[str, Any],
    city: dict[str, Any],
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Build deterministic historical API request parameters."""
    calculate_expected_hours(start_date, end_date)

    params = {
        "latitude": city["latitude"],
        "longitude": city["longitude"],
        "hourly": ",".join(source["hourly_variables"]),
        "timezone": "UTC",
        "start_date": start_date,
        "end_date": end_date,
    }

    if source_name == "open_meteo_air_quality":
        params["domains"] = "cams_europe"

    elif source_name == "open_meteo_weather_archive":
        params["models"] = "era5"
        params["temperature_unit"] = "celsius"
        params["wind_speed_unit"] = "kmh"
        params["precipitation_unit"] = "mm"

    else:
        raise ValueError(f"Unsupported historical source: {source_name}")

    return params


def normalize_unit(unit: str) -> str:
    """Normalize equivalent Unicode micro symbols."""
    return unit.strip().replace("µ", "μ")


def is_finite_number(value: Any) -> bool:
    """Check whether a value is a finite JSON number."""
    if isinstance(value, bool):
        return False

    return isinstance(value, (int, float)) and math.isfinite(value)


def validate_historical_response(
    payload: dict[str, Any],
    expected_variables: list[str],
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Validate exact historical coverage and numeric data quality."""
    expected_times = build_expected_timestamps(
        start_date,
        end_date,
    )

    inspection = inspect_hourly_data(
        payload,
        expected_variables,
    )

    hourly = payload["hourly"]

    actual_times = pd.to_datetime(
        hourly["time"],
        format="ISO8601",
        utc=True,
        errors="coerce",
    )

    valid_times = actual_times.dropna()
    unique_times = valid_times.unique()

    missing_times = expected_times.difference(unique_times)
    unexpected_times = unique_times.difference(expected_times)

    matched_times = expected_times.intersection(unique_times)

    expected_hours = len(expected_times)
    returned_hours = len(actual_times)

    timestamps_match = actual_times.equals(expected_times)

    temporal_coverage = round(
        len(matched_times) / expected_hours * 100,
        4,
    )

    units = payload.get("hourly_units", {})

    variable_checks = {}

    total_values = 0
    total_missing = 0
    total_invalid = 0
    total_valid = 0
    total_range_violations = 0

    for variable in expected_variables:
        values = hourly.get(variable)

        available = isinstance(values, list)

        if not available:
            values = []

        unit = units.get(variable)
        expected_unit = EXPECTED_UNITS[variable]

        unit_matches = isinstance(unit, str) and normalize_unit(unit) == normalize_unit(
            expected_unit
        )

        missing_count = sum(value is None for value in values)

        invalid_count = sum(value is not None and not is_finite_number(value) for value in values)

        numeric_values = [value for value in values if is_finite_number(value)]

        range_violations = 0

        for value in numeric_values:
            if variable == "relative_humidity_2m":
                if not 0 <= value <= 100:
                    range_violations += 1

            elif variable == "wind_direction_10m":
                if not 0 <= value <= 360:
                    range_violations += 1

            elif variable == "surface_pressure":
                if value <= 0:
                    range_violations += 1

            elif variable != "temperature_2m" and value < 0:
                range_violations += 1

        valid_count = len(numeric_values)

        total_values += len(values)
        total_missing += missing_count
        total_invalid += invalid_count
        total_valid += valid_count
        total_range_violations += range_violations

        variable_checks[variable] = {
            "available": available,
            "unit": unit,
            "expected_unit": expected_unit,
            "unit_matches": unit_matches,
            "expected_count": expected_hours,
            "value_count": len(values),
            "length_matches": len(values) == expected_hours,
            "missing_count": missing_count,
            "invalid_numeric_count": invalid_count,
            "valid_numeric_count": valid_count,
            "range_violation_count": range_violations,
        }

    all_variables_valid = all(
        check["available"]
        and check["unit_matches"]
        and check["length_matches"]
        and check["missing_count"] == 0
        and check["invalid_numeric_count"] == 0
        and check["range_violation_count"] == 0
        for check in variable_checks.values()
    )

    utc_offset_valid = payload.get("utc_offset_seconds") == 0

    quality_passed = (
        inspection["schema_valid"] and timestamps_match and all_variables_valid and utc_offset_valid
    )

    return {
        "expected_hours": expected_hours,
        "returned_hours": returned_hours,
        "matched_hours": len(matched_times),
        "temporal_coverage_percentage": temporal_coverage,
        "timestamps_match": timestamps_match,
        "missing_expected_hours": len(missing_times),
        "unexpected_hours": len(unexpected_times),
        "duplicate_timestamps": inspection["duplicate_timestamps"],
        "invalid_timestamps": inspection["invalid_timestamps"],
        "irregular_intervals": inspection["irregular_intervals"],
        "first_timestamp": inspection["first_timestamp"],
        "last_timestamp": inspection["last_timestamp"],
        "schema_valid": inspection["schema_valid"],
        "utc_offset_valid": utc_offset_valid,
        "expected_values": (expected_hours * len(expected_variables)),
        "returned_values": total_values,
        "valid_numeric_values": total_valid,
        "missing_values": total_missing,
        "invalid_numeric_values": total_invalid,
        "range_violations": total_range_violations,
        "quality_passed": quality_passed,
        "variables": variable_checks,
    }


def probe_historical_source(
    client: httpx.Client,
    source_name: str,
    source: dict[str, Any],
    city: dict[str, Any],
    start_date: str,
    end_date: str,
    run_id: str,
) -> dict[str, Any]:
    """Fetch and validate one historical source-period combination."""
    params = build_historical_params(
        source_name,
        source,
        city,
        start_date,
        end_date,
    )

    report = {
        "run_id": run_id,
        "city_id": city["id"],
        "city": city["name"],
        "source": source_name,
        "data_type": source["data_type"],
        "start_date": start_date,
        "end_date": end_date,
        "endpoint": source["endpoint"],
        "request_params": params,
        "requested_at_utc": datetime.now(UTC).isoformat(),
        "status": "failed",
    }

    LOGGER.info(
        "Probing %s | %s | %s to %s",
        city["name"],
        source_name,
        start_date,
        end_date,
    )

    try:
        started = perf_counter()

        response = client.get(
            source["endpoint"],
            params=params,
        )

        report["response_time_ms"] = round(
            (perf_counter() - started) * 1000,
            2,
        )

        report["http_status"] = response.status_code
        report["response_size_bytes"] = len(response.content)
        report["request_url"] = str(response.request.url)

        response.raise_for_status()

        payload = response.json()

        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object.")

        raw_filename = f"{run_id}_{city['id']}_{source_name}_{start_date}_{end_date}.json"

        raw_path = RAW_DIR / raw_filename

        save_json(raw_path, payload)

        report["raw_file"] = str(raw_path.relative_to(PROJECT_ROOT))

        report["response_metadata"] = {
            "latitude": payload.get("latitude"),
            "longitude": payload.get("longitude"),
            "elevation": payload.get("elevation"),
            "timezone": payload.get("timezone"),
            "utc_offset_seconds": payload.get("utc_offset_seconds"),
        }

        quality = validate_historical_response(
            payload,
            source["hourly_variables"],
            start_date,
            end_date,
        )

        report["quality"] = quality

        report["status"] = "success" if quality["quality_passed"] else "quality_warning"

    except httpx.HTTPStatusError as error:
        report["error"] = str(error)
        report["error_response"] = error.response.text[:1000]

    except (
        httpx.RequestError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
    ) as error:
        report["error"] = str(error)

    return report


def print_report(report: dict[str, Any]) -> None:
    """Print a readable historical probe result."""
    print("\n" + "-" * 80)
    print(f"City: {report['city']}")
    print(f"Source: {report['source']}")
    print(f"Period: {report['start_date']} to {report['end_date']}")
    print(f"Status: {report['status']}")
    print(f"HTTP status: {report.get('http_status')}")
    print(f"Response time: {report.get('response_time_ms')} ms")

    quality = report.get("quality")

    if quality is None:
        print(f"Error: {report.get('error')}")
        return

    print(f"Hours: {quality['returned_hours']}/{quality['expected_hours']}")

    print(f"Temporal coverage: {quality['temporal_coverage_percentage']}%")

    print(f"Exact timestamp match: {quality['timestamps_match']}")

    print(f"Values: {quality['returned_values']}/{quality['expected_values']}")

    print(f"Valid numeric values: {quality['valid_numeric_values']}")

    print(f"Missing values: {quality['missing_values']}")
    print(f"Invalid numeric values: {quality['invalid_numeric_values']}")
    print(f"Range violations: {quality['range_violations']}")

    print("\nVARIABLE QUALITY")

    for variable, check in quality["variables"].items():
        print(
            f"  {variable}: "
            f"count={check['value_count']}, "
            f"missing={check['missing_count']}, "
            f"invalid={check['invalid_numeric_count']}, "
            f"range_violations="
            f"{check['range_violation_count']}, "
            f"unit={check['unit']}, "
            f"unit_matches={check['unit_matches']}"
        )


def build_run_summary(
    reports: list[dict[str, Any]],
    run_id: str,
    city: dict[str, Any],
) -> dict[str, Any]:
    """Aggregate historical probe results."""
    qualities = [report["quality"] for report in reports if "quality" in report]

    successful = sum(report["status"] == "success" for report in reports)

    warnings = sum(report["status"] == "quality_warning" for report in reports)

    failed = sum(report["status"] == "failed" for report in reports)

    expected_hours = sum(
        calculate_expected_hours(
            report["start_date"],
            report["end_date"],
        )
        for report in reports
    )

    expected_values = sum(
        calculate_expected_hours(
            report["start_date"],
            report["end_date"],
        )
        * len(report["request_params"]["hourly"].split(","))
        for report in reports
    )

    return {
        "run_id": run_id,
        "city_id": city["id"],
        "city": city["name"],
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "total_requests": len(reports),
        "successful_requests": successful,
        "requests_with_warnings": warnings,
        "failed_requests": failed,
        "all_requests_passed": (bool(reports) and successful == len(reports)),
        "expected_hourly_records": expected_hours,
        "returned_hourly_records": sum(quality["returned_hours"] for quality in qualities),
        "expected_values": expected_values,
        "returned_values": sum(quality["returned_values"] for quality in qualities),
        "valid_numeric_values": sum(quality["valid_numeric_values"] for quality in qualities),
        "missing_values": sum(quality["missing_values"] for quality in qualities),
        "invalid_numeric_values": sum(quality["invalid_numeric_values"] for quality in qualities),
        "range_violations": sum(quality["range_violations"] for quality in qualities),
        "missing_expected_hours": sum(quality["missing_expected_hours"] for quality in qualities),
        "unchecked_requests": len(reports) - len(qualities),
        "reports": reports,
    }


def main() -> int:
    """Execute historical availability probes."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    city_config = load_yaml(CONFIG_DIR / "cities.yaml")
    source_config = load_yaml(CONFIG_DIR / "sources.yaml")

    cities = {city["id"]: city for city in city_config["cities"]}

    parser = argparse.ArgumentParser(description="Probe historical data availability.")

    parser.add_argument(
        "--city",
        choices=sorted(cities),
        default="sarajevo",
    )

    parser.add_argument("--start-date")
    parser.add_argument("--end-date")

    args = parser.parse_args()

    if bool(args.start_date) != bool(args.end_date):
        parser.error("--start-date and --end-date must be used together.")

    if args.start_date and args.end_date:
        try:
            calculate_expected_hours(
                args.start_date,
                args.end_date,
            )
        except ValueError as error:
            parser.error(str(error))

        periods = ((args.start_date, args.end_date),)
    else:
        periods = PROBE_PERIODS

    city = cities[args.city]

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    reports = []

    with httpx.Client(
        timeout=60.0,
        headers={
            "User-Agent": "AirSense-BiH/0.1.0",
        },
    ) as client:
        for source_name in HISTORICAL_SOURCES:
            source = source_config["sources"][source_name]

            if not source.get("enabled", False):
                LOGGER.warning(
                    "Skipping disabled source: %s",
                    source_name,
                )
                continue

            for start_date, end_date in periods:
                report = probe_historical_source(
                    client,
                    source_name,
                    source,
                    city,
                    start_date,
                    end_date,
                    run_id,
                )

                reports.append(report)
                print_report(report)

    summary = build_run_summary(
        reports,
        run_id,
        city,
    )

    report_path = REPORT_DIR / (f"{run_id}_{city['id']}_historical_discovery.json")

    save_json(report_path, summary)

    print("\n" + "=" * 80)
    print("AIRSENSE BIH — HISTORICAL AVAILABILITY SUMMARY")
    print("=" * 80)

    for key, value in summary.items():
        if key != "reports":
            print(f"{key}: {value}")

    print(f"\nReport: {report_path.relative_to(PROJECT_ROOT)}")

    return 0 if summary["all_requests_passed"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
