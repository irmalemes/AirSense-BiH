"""Import previously collected OpenAQ measurements into PostgreSQL."""

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml
from scripts.probe_openaq_historical import normalize_record
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from airsense.db.models import ObservedPM25Hourly
from airsense.db.session import session_scope
from airsense.ingestion.bronze import store_raw_response

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORT_DIR = PROJECT_ROOT / "data/reports/openaq/historical"

PRIMARY_KEY_COLUMNS = (
    "source_id",
    "sensor_id",
    "timestamp_utc",
)


def load_json(path: Path) -> dict:
    """Read a previously collected JSON document."""
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def load_config() -> dict:
    """Read observed sensor configuration."""
    path = PROJECT_ROOT / "configs/observed_sensors.yaml"

    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)["observed_sensors"]


def find_report(city_id: str) -> dict:
    """Find the latest complete four-period discovery report."""
    paths = sorted(
        REPORT_DIR.glob(f"*_{city_id}_observed_historical_discovery.json"),
        reverse=True,
    )

    for path in paths:
        report = load_json(path)

        if (
            report.get("all_planned_periods_completed")
            and report.get("planned_periods") == 4
            and len(report.get("reports", [])) == 4
        ):
            return report

    raise FileNotFoundError(f"No complete discovery report for {city_id}.")


def store_page(
    period: dict,
    request: dict,
    payload: dict,
) -> int:
    """Preserve the original observed API payload."""
    response = {
        "payload": payload,
        "http_status": request["http_status"],
        "response_time_ms": request.get("response_time_ms"),
        "response_size_bytes": request.get("response_size_bytes"),
        "retrieved_at": datetime.fromisoformat(request["requested_at_utc"]),
    }

    return store_raw_response(
        source_id="openaq",
        city_id=period["city_id"],
        start_date=period["start_date"],
        end_date=period["end_date"],
        endpoint=request["endpoint"],
        params=request["request_params"],
        response=response,
    )


def build_observed_rows(
    period: dict,
    config: dict,
) -> list[dict]:
    """Normalize observations while retaining quality flags."""
    collected = []

    for request in period["request_reports"]:
        if request["status"] != "success":
            raise ValueError("Incomplete OpenAQ request.")

        payload = load_json(PROJECT_ROOT / request["raw_file"])

        raw_id = store_page(
            period,
            request,
            payload,
        )

        for record in payload["results"]:
            normalized = normalize_record(
                record,
                expected_parameter_id=config["parameter_id"],
                expected_parameter_name=config["parameter_name"],
                expected_unit=config["expected_unit"],
            )

            collected.append((normalized, raw_id))

    timestamp_counts = Counter(
        item["timestamp"] for item, _ in collected if pd.notna(item["timestamp"])
    )

    start = pd.Timestamp(period["start_date"], tz="UTC")

    end = pd.Timestamp(period["end_date"], tz="UTC") + pd.Timedelta(days=1)

    rows = []

    for item, raw_id in collected:
        timestamp = item["timestamp"]
        interval_end = item["interval_end"]

        if pd.isna(timestamp) or pd.isna(interval_end):
            continue

        if not start <= timestamp < end:
            continue

        if timestamp_counts[timestamp] != 1:
            continue

        valid = (
            item["valid_value"]
            and item["interval_valid"]
            and item["parameter_valid"]
            and item["unit_valid"]
            and not item["has_source_flags"]
            and not item["unknown_flag_status"]
        )

        value = item["value"]

        if item["missing_value"] or item["invalid_numeric"]:
            value = None

        flag_status = None if item["unknown_flag_status"] else item["has_source_flags"]

        rows.append(
            {
                "source_id": "openaq",
                "sensor_id": period["sensor_id"],
                "timestamp_utc": timestamp.to_pydatetime(),
                "city_id": period["city_id"],
                "location_id": period["location_id"],
                "interval_end_utc": interval_end.to_pydatetime(),
                "pm25": value,
                "station_latitude": period["station_latitude"],
                "station_longitude": period["station_longitude"],
                "has_source_flags": flag_status,
                "is_valid": bool(valid),
                "quality_details": {
                    "missing_value": item["missing_value"],
                    "invalid_numeric": item["invalid_numeric"],
                    "negative_value": item["negative_value"],
                    "interval_valid": item["interval_valid"],
                    "parameter_valid": item["parameter_valid"],
                    "unit_valid": item["unit_valid"],
                    "unknown_flag_status": item["unknown_flag_status"],
                    "coverage_metadata_valid": item["coverage_metadata_valid"],
                    "coordinates_missing": item["coordinates_missing"],
                    "license_id": period["license_id"],
                },
                "raw_response_id": raw_id,
            }
        )

    return rows


def upsert_observed(rows: list[dict]) -> int:
    """Persist observed measurements without duplicate keys."""
    if not rows:
        return 0

    with session_scope() as session:
        for offset in range(0, len(rows), 500):
            batch = rows[offset : offset + 500]

            statement = insert(ObservedPM25Hourly).values(batch)

            updates = {
                key: getattr(statement.excluded, key)
                for key in batch[0]
                if key not in PRIMARY_KEY_COLUMNS
            }

            updates["updated_at"] = func.now()

            statement = statement.on_conflict_do_update(
                index_elements=list(PRIMARY_KEY_COLUMNS),
                set_=updates,
            )

            session.execute(statement)

    return len(rows)


def main() -> int:
    """Import verified historical OpenAQ discovery data."""
    config = load_config()

    total_processed = 0
    total_valid = 0

    for candidate in config["candidates"]:
        if not candidate["enabled_for_discovery"]:
            continue

        city_id = candidate["city_id"]
        report = find_report(city_id)

        for period in report["reports"]:
            rows = build_observed_rows(period, config)

            valid = sum(row["is_valid"] for row in rows)

            expected_valid = period["quality"]["valid_unique_hours"]

            if valid != expected_valid:
                raise ValueError(
                    f"Valid measurement mismatch for {city_id}: {valid} != {expected_valid}"
                )

            processed = upsert_observed(rows)

            total_processed += processed
            total_valid += valid

            print(f"{city_id} | {period['start_date']} | processed={processed} | valid={valid}")

    with session_scope() as session:
        total = session.scalar(select(func.count()).select_from(ObservedPM25Hourly))

        valid_count = session.scalar(
            select(func.count())
            .select_from(ObservedPM25Hourly)
            .where(ObservedPM25Hourly.is_valid.is_(True))
        )

    print("\nOBSERVED IMPORT SUMMARY")
    print(f"Processed measurements: {total_processed}")
    print(f"Processed valid measurements: {total_valid}")
    print(f"Total database measurements: {total}")
    print(f"Valid database measurements: {valid_count}")
    print(f"Invalid database measurements: {total - valid_count}")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
