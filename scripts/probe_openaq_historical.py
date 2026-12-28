"""Discover historical observed PM2.5 availability through OpenAQ."""

import argparse
import logging
import math
import sys
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from time import sleep
from typing import Any

import httpx
import pandas as pd
from scripts.probe_historical_availability import (
    PROBE_PERIODS,
    normalize_unit,
)
from scripts.probe_openaq import (
    Settings,
    load_yaml,
    probe_endpoint,
    save_json,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
REPORT_DIR = PROJECT_ROOT / "data/reports/openaq/historical"

LOGGER = logging.getLogger(__name__)


def as_mapping(value: Any) -> dict:
    """Return a dictionary or an empty mapping."""
    return value if isinstance(value, dict) else {}


def build_expected_timestamps(
    start_date: str,
    end_date: str,
) -> pd.DatetimeIndex:
    """Build the expected inclusive-date UTC hourly timeline."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    if end < start:
        raise ValueError("End date cannot precede start date.")

    return pd.date_range(
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        freq="h",
        tz="UTC",
        inclusive="left",
    )


def build_request_params(
    start_date: str,
    end_date: str,
    page: int = 1,
    page_size: int = 1000,
) -> dict:
    """Build OpenAQ historical hourly request parameters."""
    expected = build_expected_timestamps(start_date, end_date)

    if page < 1:
        raise ValueError("Page must be positive.")

    if not 1 <= page_size <= 1000:
        raise ValueError("Invalid page size.")

    end_boundary = expected[-1] + pd.Timedelta(hours=1)

    return {
        "datetime_from": expected[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "datetime_to": end_boundary.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "limit": page_size,
        "page": page,
    }


def parse_timestamp(value: Any):
    """Parse an explicitly timezone-aware timestamp."""
    if not isinstance(value, str):
        return pd.NaT

    try:
        timestamp = pd.Timestamp(value)

        if pd.isna(timestamp) or timestamp.tzinfo is None:
            return pd.NaT

        return timestamp.tz_convert("UTC")

    except (ValueError, TypeError, OverflowError):
        return pd.NaT


def is_finite_number(value: Any) -> bool:
    """Reject nulls, booleans and non-finite numbers."""
    if type(value) not in (int, float):
        return False

    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def valid_coverage_metadata(coverage: dict) -> bool:
    """Check basic consistency of source coverage metadata."""
    expected = coverage.get("expectedCount")
    observed = coverage.get("observedCount")

    if type(expected) is not int or expected <= 0:
        return False

    if type(observed) is not int or observed < 0:
        return False

    for field in ("percentComplete", "percentCoverage"):
        value = coverage.get(field)

        if not is_finite_number(value):
            return False

        if not 0 <= value <= 100:
            return False

    return observed <= expected


def normalize_record(
    record: dict,
    expected_parameter_id: int = 2,
    expected_parameter_name: str = "pm25",
    expected_unit: str = "µg/m³",
) -> dict:
    """Extract hourly measurements and independent quality flags."""
    period = as_mapping(record.get("period"))
    parameter = as_mapping(record.get("parameter"))
    flag_info = as_mapping(record.get("flagInfo"))
    coverage = as_mapping(record.get("coverage"))

    start = parse_timestamp(as_mapping(period.get("datetimeFrom")).get("utc"))

    end = parse_timestamp(as_mapping(period.get("datetimeTo")).get("utc"))

    value = record.get("value")
    unit = parameter.get("units")
    has_flags = flag_info.get("hasFlags")

    finite_numeric = is_finite_number(value)

    interval_valid = (
        pd.notna(start)
        and pd.notna(end)
        and end - start == pd.Timedelta(hours=1)
        and start == start.floor("h")
        and period.get("interval") == "01:00:00"
    )

    parameter_valid = (
        type(parameter.get("id")) is int
        and parameter.get("id") == expected_parameter_id
        and parameter.get("name") == expected_parameter_name
    )

    unit_valid = isinstance(unit, str) and normalize_unit(unit) == normalize_unit(expected_unit)

    return {
        "timestamp": start,
        "interval_end": end,
        "value": value,
        "missing_value": value is None,
        "invalid_numeric": (value is not None and not finite_numeric),
        "negative_value": finite_numeric and value < 0,
        "interval_valid": bool(interval_valid),
        "parameter_valid": parameter_valid,
        "unit_valid": unit_valid,
        "valid_value": finite_numeric and value >= 0,
        "has_source_flags": has_flags is True,
        "unknown_flag_status": type(has_flags) is not bool,
        "coverage_metadata_valid": (valid_coverage_metadata(coverage)),
        "coordinates_missing": (record.get("coordinates") is None),
    }


def validate_measurements(
    records: list[dict],
    start_date: str,
    end_date: str,
    config: dict,
) -> dict:
    """Calculate independent temporal and measurement quality metrics."""
    expected = build_expected_timestamps(start_date, end_date)

    expected_set = set(expected)

    rows = [
        normalize_record(
            record,
            expected_parameter_id=config["parameter_id"],
            expected_parameter_name=config["parameter_name"],
            expected_unit=config["expected_unit"],
        )
        for record in records
    ]

    valid_timestamps = [row["timestamp"] for row in rows if pd.notna(row["timestamp"])]

    timestamp_counts = Counter(valid_timestamps)

    unique_timestamps = set(valid_timestamps)

    matched = expected_set & unique_timestamps
    missing = expected_set - unique_timestamps
    unexpected = unique_timestamps - expected_set

    duplicate_timestamps = sum(count - 1 for count in timestamp_counts.values() if count > 1)

    valid_rows = [
        row
        for row in rows
        if (
            row["timestamp"] in expected_set
            and timestamp_counts[row["timestamp"]] == 1
            and row["valid_value"]
            and row["interval_valid"]
            and row["parameter_valid"]
            and row["unit_valid"]
            and not row["has_source_flags"]
            and not row["unknown_flag_status"]
        )
    ]

    valid_hours = {row["timestamp"] for row in valid_rows}

    values = pd.Series(
        [row["value"] for row in valid_rows],
        dtype="float64",
    )

    statistics = None

    if not values.empty:
        statistics = {
            "count": int(values.count()),
            "mean": round(float(values.mean()), 4),
            "std": (round(float(values.std()), 4) if len(values) > 1 else None),
            "min": float(values.min()),
            "q25": float(values.quantile(0.25)),
            "median": float(values.median()),
            "q75": float(values.quantile(0.75)),
            "max": float(values.max()),
        }

    quality = {
        "expected_hours": len(expected),
        "returned_records": len(records),
        "unique_timestamps": len(unique_timestamps),
        "matched_expected_hours": len(matched),
        "missing_expected_hours": len(missing),
        "unexpected_hours": len(unexpected),
        "duplicate_timestamps": duplicate_timestamps,
        "invalid_timestamps": (len(rows) - len(valid_timestamps)),
        "chronological_order": (valid_timestamps == sorted(valid_timestamps)),
        "missing_values": sum(row["missing_value"] for row in rows),
        "invalid_numeric_values": sum(row["invalid_numeric"] for row in rows),
        "negative_concentrations": sum(row["negative_value"] for row in rows),
        "invalid_intervals": sum(not row["interval_valid"] for row in rows),
        "invalid_parameters": sum(not row["parameter_valid"] for row in rows),
        "invalid_units": sum(not row["unit_valid"] for row in rows),
        "source_flagged_records": sum(row["has_source_flags"] for row in rows),
        "unknown_flag_status": sum(row["unknown_flag_status"] for row in rows),
        "coverage_metadata_anomalies": sum(not row["coverage_metadata_valid"] for row in rows),
        "missing_record_coordinates": sum(row["coordinates_missing"] for row in rows),
        "valid_measurement_records": len(valid_rows),
        "valid_unique_hours": len(valid_hours),
        "temporal_coverage_percentage": round(len(matched) / len(expected) * 100, 4),
        "valid_coverage_percentage": round(len(valid_hours) / len(expected) * 100, 4),
        "missing_timestamps_utc": [timestamp.isoformat() for timestamp in sorted(missing)],
        "unexpected_timestamps_utc": [timestamp.isoformat() for timestamp in sorted(unexpected)],
        "unusable_observed_timestamps_utc": [
            timestamp.isoformat() for timestamp in sorted(matched - valid_hours)
        ],
        "statistics": statistics,
    }

    quality["all_returned_records_valid"] = bool(records) and len(valid_rows) == len(records)

    return quality


def fetch_hourly_records(
    client: httpx.Client,
    candidate: dict,
    start_date: str,
    end_date: str,
    run_id: str,
    page_size: int = 1000,
    max_pages: int = 20,
    request_interval: float = 2,
) -> tuple[list[dict], list[dict], bool, str]:
    """Fetch paginated hourly records and preserve raw responses."""
    if max_pages < 1:
        raise ValueError("Maximum pages must be positive.")

    if request_interval < 0:
        raise ValueError("Request interval cannot be negative.")

    records = []
    reports = []
    seen_pages = set()

    sensor_id = candidate["sensor_id"]
    city_id = candidate["city_id"]

    for page in range(1, max_pages + 1):
        params = build_request_params(
            start_date,
            end_date,
            page=page,
            page_size=page_size,
        )

        name = f"historical_{city_id}_{sensor_id}_{start_date}_{end_date}_page_{page:04d}"

        report = probe_endpoint(
            client=client,
            name=name,
            endpoint=f"/sensors/{sensor_id}/hours",
            params=params,
            run_id=run_id,
        )

        reports.append(report)

        if report["status"] != "success":
            return (
                records,
                reports,
                False,
                "request_failed_or_invalid",
            )

        raw_path = PROJECT_ROOT / report["raw_file"]

        import json

        with raw_path.open(encoding="utf-8") as file:
            payload = json.load(file)

        metadata = payload["meta"]
        page_records = payload["results"]

        if metadata.get("page") != page:
            return (
                records,
                reports,
                False,
                "unexpected_page_number",
            )

        if metadata.get("limit") != page_size:
            return (
                records,
                reports,
                False,
                "unexpected_page_limit",
            )

        if len(page_records) > page_size:
            return (
                records,
                reports,
                False,
                "unexpected_page_size",
            )

        if not page_records:
            return records, reports, True, "empty_page"

        signature = json.dumps(
            page_records,
            sort_keys=True,
            ensure_ascii=False,
        )

        if signature in seen_pages:
            return (
                records,
                reports,
                False,
                "repeated_page",
            )

        seen_pages.add(signature)
        records.extend(page_records)

        if len(page_records) < page_size:
            return (
                records,
                reports,
                True,
                "last_partial_page",
            )

        if page < max_pages:
            sleep(request_interval)

    return (
        records,
        reports,
        False,
        "maximum_pages_reached",
    )


def probe_sensor_period(
    client: httpx.Client,
    candidate: dict,
    start_date: str,
    end_date: str,
    config: dict,
    run_id: str,
) -> dict:
    """Discover one sensor-period combination."""
    execution = config["discovery"]

    records, reports, complete, stop_reason = fetch_hourly_records(
        client=client,
        candidate=candidate,
        start_date=start_date,
        end_date=end_date,
        run_id=run_id,
        page_size=execution["page_size"],
        max_pages=execution["max_pages"],
        request_interval=execution["request_interval_seconds"],
    )

    quality = validate_measurements(
        records,
        start_date,
        end_date,
        config,
    )

    if not complete:
        status = "failed"
    elif not records:
        status = "no_data"
    elif (
        not quality["all_returned_records_valid"]
        or not quality["chronological_order"]
        or quality["coverage_metadata_anomalies"] > 0
    ):
        status = "quality_warning"
    else:
        status = "success"

    return {
        "run_id": run_id,
        "city_id": candidate["city_id"],
        "city": candidate["city"],
        "location_id": candidate["location_id"],
        "sensor_id": candidate["sensor_id"],
        "provider": "OpenAQ",
        "upstream_provider": candidate["provider_name"],
        "data_type": "observed",
        "parameter": config["parameter_name"],
        "unit": config["expected_unit"],
        "station_latitude": candidate["latitude"],
        "station_longitude": candidate["longitude"],
        "license_id": candidate["license_id"],
        "start_date": start_date,
        "end_date": end_date,
        "status": status,
        "pagination_complete": complete,
        "pagination_stop_reason": stop_reason,
        "pages_requested": len(reports),
        "quality": quality,
        "request_reports": reports,
    }


def build_run_summary(
    reports: list[dict],
    run_id: str,
    candidate: dict,
) -> dict:
    """Aggregate discovery metrics for one sensor."""
    statuses = Counter(report["status"] for report in reports)

    expected = sum(report["quality"]["expected_hours"] for report in reports)

    completed_reports = [report for report in reports if report["pagination_complete"]]

    assessed_hours = sum(report["quality"]["expected_hours"] for report in completed_reports)

    matched = sum(report["quality"]["matched_expected_hours"] for report in completed_reports)

    valid = sum(report["quality"]["valid_unique_hours"] for report in completed_reports)

    return {
        "run_id": run_id,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "city_id": candidate["city_id"],
        "city": candidate["city"],
        "sensor_id": candidate["sensor_id"],
        "total_periods": len(reports),
        "successful_periods": statuses["success"],
        "periods_with_warnings": statuses["quality_warning"],
        "periods_without_data": statuses["no_data"],
        "failed_periods": statuses["failed"],
        "expected_hours": expected,
        "assessed_hours": assessed_hours,
        "unchecked_hours": expected - assessed_hours,
        "returned_records": sum(report["quality"]["returned_records"] for report in reports),
        "matched_expected_hours": matched,
        "valid_unique_hours": valid,
        "missing_expected_hours": assessed_hours - matched,
        "temporal_coverage_percentage": (
            round(matched / assessed_hours * 100, 4) if assessed_hours else None
        ),
        "valid_coverage_percentage": (
            round(valid / assessed_hours * 100, 4) if assessed_hours else None
        ),
        "all_requests_completed": (bool(reports) and len(completed_reports) == len(reports)),
        "full_temporal_coverage": (
            expected > 0 and assessed_hours == expected and matched == expected
        ),
        "reports": reports,
    }


def print_report(report: dict) -> None:
    """Print the result of one historical discovery period."""
    quality = report["quality"]

    print("\n" + "=" * 70)
    print(f"City: {report['city']}")
    print(f"Sensor ID: {report['sensor_id']}")
    print(f"Period: {report['start_date']} to {report['end_date']}")
    print(f"Status: {report['status']}")
    print(f"Pagination complete: {report['pagination_complete']}")

    for key, value in quality.items():
        if key not in {
            "statistics",
            "missing_timestamps_utc",
            "unexpected_timestamps_utc",
            "unusable_observed_timestamps_utc",
        }:
            print(f"{key}: {value}")

    print("\nValid measurement statistics:")

    for key, value in (quality["statistics"] or {}).items():
        print(f"  {key}: {value}")

    print("\nMissing UTC timestamps:")

    for timestamp in quality["missing_timestamps_utc"]:
        print(f"  {timestamp}")


def main() -> int:
    """Run historical discovery for one configured sensor."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    config = load_yaml(CONFIG_DIR / "observed_sensors.yaml")["observed_sensors"]

    candidates = {
        candidate["city_id"]: candidate
        for candidate in config["candidates"]
        if candidate["enabled_for_discovery"]
    }

    parser = argparse.ArgumentParser(description="Discover historical OpenAQ measurements.")

    parser.add_argument(
        "--city",
        choices=sorted(candidates),
        default="sarajevo",
    )

    parser.add_argument("--start-date")
    parser.add_argument("--end-date")

    args = parser.parse_args()

    if bool(args.start_date) != bool(args.end_date):
        parser.error("--start-date and --end-date must be provided together.")

    periods = [(args.start_date, args.end_date)] if args.start_date else PROBE_PERIODS

    for start_date, end_date in periods:
        build_expected_timestamps(start_date, end_date)

    candidate = candidates[args.city]

    settings = Settings()
    api_key = settings.openaq_api_key.get_secret_value().strip()

    if not api_key:
        LOGGER.error("OpenAQ API key is missing.")
        return 1

    sources = load_yaml(CONFIG_DIR / "sources.yaml")["sources"]

    base_url = sources["openaq"]["endpoint"]

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    reports = []

    with httpx.Client(
        base_url=base_url,
        timeout=config["discovery"]["request_timeout_seconds"],
        headers={
            "X-API-Key": api_key,
            "Accept": "application/json",
            "User-Agent": "AirSense-BiH/0.1.0",
        },
    ) as client:
        for index, (start_date, end_date) in enumerate(periods):
            report = probe_sensor_period(
                client,
                candidate,
                start_date,
                end_date,
                config,
                run_id,
            )

            reports.append(report)
            print_report(report)

            if any(
                request.get("http_status") in (401, 403, 429)
                for request in report["request_reports"]
            ):
                LOGGER.error("Stopping after authentication or rate limit error.")
                break

            if index < len(periods) - 1:
                sleep(config["discovery"]["request_interval_seconds"])

    summary = build_run_summary(
        reports,
        run_id,
        candidate,
    )

    summary["planned_periods"] = len(periods)

    summary["all_planned_periods_completed"] = (
        len(reports) == len(periods) and summary["all_requests_completed"]
    )

    output_path = REPORT_DIR / (
        f"{run_id}_{candidate['city_id']}_observed_historical_discovery.json"
    )

    save_json(output_path, summary)

    print("\n" + "=" * 70)
    print("OBSERVED HISTORICAL DISCOVERY SUMMARY")
    print("=" * 70)

    for key, value in summary.items():
        if key != "reports":
            print(f"{key}: {value}")

    print(f"\nReport: {output_path.relative_to(PROJECT_ROOT)}")

    return 0 if summary["all_planned_periods_completed"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
