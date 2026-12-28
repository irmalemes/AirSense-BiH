"""Consolidate historical discovery reports into coverage and quality summaries."""

import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median
from typing import Any

import pandas as pd
import yaml
from scripts.probe_historical_availability import calculate_expected_hours

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "historical"
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "historical"

HISTORICAL_SOURCES = (
    "open_meteo_air_quality",
    "open_meteo_weather_archive",
)

DISCOVERY_PERIODS = (
    ("2024-01-01", "2024-01-07"),
    ("2024-02-28", "2024-03-01"),
    ("2024-07-01", "2024-07-07"),
    ("2025-12-25", "2025-12-31"),
)

BACKFILL_START = "2024-01-01"
BACKFILL_END = "2025-12-31"

QUALITY_FIELDS = (
    "missing_values",
    "invalid_numeric_values",
    "range_violations",
    "missing_expected_hours",
    "duplicate_timestamps",
    "invalid_timestamps",
    "unexpected_hours",
)


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML configuration file."""
    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def load_latest_reports(
    report_dir: Path,
) -> dict[str, dict[str, Any]]:
    """Select the latest historical report for each city."""
    latest_reports = {}

    for path in sorted(report_dir.glob("*_historical_discovery.json")):
        with path.open(encoding="utf-8") as file:
            report = json.load(file)

        city_id = report["city_id"]
        current = latest_reports.get(city_id)

        if current is None or report["run_id"] > current["run_id"]:
            report["report_file"] = str(path.relative_to(PROJECT_ROOT))
            latest_reports[city_id] = report

    return latest_reports


def build_request_rows(
    latest_reports: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten historical reports into request-level records."""
    rows = []

    for city_id, city_report in sorted(latest_reports.items()):
        for report in city_report["reports"]:
            quality = report.get("quality") or {}
            params = report["request_params"]
            metadata = report.get("response_metadata") or {}

            start_date = report["start_date"]
            end_date = report["end_date"]

            expected_hours = calculate_expected_hours(
                start_date,
                end_date,
            )

            variables = [
                variable.strip() for variable in params["hourly"].split(",") if variable.strip()
            ]

            row = {
                "city_id": city_id,
                "city": city_report["city"],
                "source": report["source"],
                "status": report["status"],
                "start_date": start_date,
                "end_date": end_date,
                "domain": params.get("domains"),
                "model": params.get("models"),
                "requested_latitude": params.get("latitude"),
                "requested_longitude": params.get("longitude"),
                "returned_latitude": metadata.get("latitude"),
                "returned_longitude": metadata.get("longitude"),
                "http_status": report.get("http_status"),
                "response_time_ms": report.get("response_time_ms"),
                "expected_hours": expected_hours,
                "returned_hours": quality.get("returned_hours", 0),
                "matched_hours": quality.get("matched_hours", 0),
                "expected_values": (expected_hours * len(variables)),
                "returned_values": quality.get("returned_values", 0),
                "valid_numeric_values": quality.get("valid_numeric_values", 0),
                "temporal_coverage_percentage": quality.get("temporal_coverage_percentage"),
                "timestamps_match": quality.get("timestamps_match"),
                "schema_valid": quality.get("schema_valid"),
                "quality_passed": quality.get("quality_passed"),
                "validation_performed": bool(quality),
                "run_id": city_report["run_id"],
                "raw_file": report.get("raw_file"),
                "report_file": city_report["report_file"],
            }

            for field in QUALITY_FIELDS:
                row[field] = quality.get(field)

            rows.append(row)

    return rows


def build_expected_combinations(
    city_ids: list[str],
    sources: tuple[str, ...],
    periods: tuple[tuple[str, str], ...],
) -> set[tuple[str, str, str, str]]:
    """Build the complete historical discovery request matrix."""
    return {
        (city_id, source, start_date, end_date)
        for city_id in city_ids
        for source in sources
        for start_date, end_date in periods
    }


def request_key(
    row: dict[str, Any],
) -> tuple[str, str, str, str]:
    """Return the composite key of a historical request."""
    return (
        row["city_id"],
        row["source"],
        row["start_date"],
        row["end_date"],
    )


def calculate_latency(
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calculate descriptive API response latency statistics."""
    values = [row["response_time_ms"] for row in rows if row["response_time_ms"] is not None]

    if not values:
        return {
            "sample_count": 0,
            "min_ms": None,
            "mean_ms": None,
            "median_ms": None,
            "max_ms": None,
        }

    return {
        "sample_count": len(values),
        "min_ms": round(min(values), 2),
        "mean_ms": round(mean(values), 2),
        "median_ms": round(median(values), 2),
        "max_ms": round(max(values), 2),
    }


def percentage(
    numerator: int,
    denominator: int,
) -> float | None:
    """Calculate a percentage without dividing by zero."""
    if denominator == 0:
        return None

    return round(numerator / denominator * 100, 4)


def aggregate_metrics(
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate request-level coverage and quality metrics."""
    status_counts = Counter(row["status"] for row in rows)

    expected_hours = sum(row["expected_hours"] for row in rows)

    returned_hours = sum(row["returned_hours"] for row in rows)

    matched_hours = sum(row["matched_hours"] for row in rows)

    expected_values = sum(row["expected_values"] for row in rows)

    returned_values = sum(row["returned_values"] for row in rows)

    valid_values = sum(row["valid_numeric_values"] for row in rows)

    quality_metrics = {}

    for field in QUALITY_FIELDS:
        quality_metrics[field] = sum(row[field] for row in rows if row[field] is not None)

        quality_metrics[f"{field}_unchecked"] = sum(row[field] is None for row in rows)

    return {
        "total_requests": len(rows),
        "successful_requests": status_counts["success"],
        "requests_with_warnings": status_counts["quality_warning"],
        "failed_requests": status_counts["failed"],
        "expected_hourly_records": expected_hours,
        "returned_hourly_records": returned_hours,
        "matched_hourly_records": matched_hours,
        "expected_values": expected_values,
        "returned_values": returned_values,
        "valid_numeric_values": valid_values,
        "temporal_coverage_percentage": percentage(
            matched_hours,
            expected_hours,
        ),
        "numeric_completeness_percentage": percentage(
            valid_values,
            expected_values,
        ),
        "exact_timestamp_matches": sum(row["timestamps_match"] is True for row in rows),
        "valid_schemas": sum(row["schema_valid"] is True for row in rows),
        "quality_passed_requests": sum(row["quality_passed"] is True for row in rows),
        "unchecked_requests": sum(not row["validation_performed"] for row in rows),
        "quality_metrics": quality_metrics,
        "latency": calculate_latency(rows),
    }


def build_backfill_estimate(
    city_count: int,
    source_variables: dict[str, list[str]],
) -> dict[str, Any]:
    """Estimate the planned historical backfill volume."""
    hours_per_city = calculate_expected_hours(
        BACKFILL_START,
        BACKFILL_END,
    )

    source_count = len(source_variables)

    variables_per_city_hour = sum(len(variables) for variables in source_variables.values())

    return {
        "start_date": BACKFILL_START,
        "end_date": BACKFILL_END,
        "city_count": city_count,
        "source_count": source_count,
        "hours_per_city": hours_per_city,
        "potential_city_hour_rows": (hours_per_city * city_count),
        "potential_source_hourly_records": (hours_per_city * city_count * source_count),
        "potential_numeric_values": (hours_per_city * city_count * variables_per_city_hour),
        "availability_verified": False,
    }


def build_summary(
    rows: list[dict[str, Any]],
    city_ids: list[str],
    source_variables: dict[str, list[str]],
    periods: tuple[tuple[str, str], ...] = DISCOVERY_PERIODS,
) -> dict[str, Any]:
    """Build the consolidated historical coverage report."""
    sources = tuple(source_variables)

    expected = build_expected_combinations(
        city_ids,
        sources,
        periods,
    )

    counts = Counter(request_key(row) for row in rows)
    actual = set(counts)

    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)

    duplicates = sorted(key for key, count in counts.items() if count > 1)

    successful = {
        request_key(row)
        for row in rows
        if row["status"] == "success" and row["quality_passed"] is True
    }

    successful_expected = successful & expected

    expected_hours = sum(
        calculate_expected_hours(start_date, end_date) for _, _, start_date, end_date in expected
    )

    expected_values = sum(
        calculate_expected_hours(start_date, end_date) * len(source_variables[source])
        for _, source, start_date, end_date in expected
    )

    complete_cities = [
        city_id
        for city_id in sorted(city_ids)
        if all(
            (city_id, source, start_date, end_date) in successful_expected
            for source in sources
            for start_date, end_date in periods
        )
    ]

    overall = aggregate_metrics(rows)

    coverage_complete = (
        bool(expected)
        and not missing
        and not unexpected
        and not duplicates
        and successful_expected == expected
        and overall["matched_hourly_records"] == expected_hours
        and overall["returned_hourly_records"] == expected_hours
        and overall["returned_values"] == expected_values
        and overall["valid_numeric_values"] == expected_values
        and overall["unchecked_requests"] == 0
    )

    city_metrics = {
        city_id: aggregate_metrics([row for row in rows if row["city_id"] == city_id])
        for city_id in sorted(city_ids)
    }

    source_metrics = {
        source: aggregate_metrics([row for row in rows if row["source"] == source])
        for source in sources
    }

    period_metrics = {
        f"{start_date}_{end_date}": aggregate_metrics(
            [row for row in rows if row["start_date"] == start_date and row["end_date"] == end_date]
        )
        for start_date, end_date in periods
    }

    backfill = build_backfill_estimate(
        len(city_ids),
        source_variables,
    )

    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "selection_policy": "latest_report_per_city",
        "coverage_complete": coverage_complete,
        "expected_cities": len(city_ids),
        "discovered_cities": len({row["city_id"] for row in rows}),
        "complete_cities": len(complete_cities),
        "expected_combinations": len(expected),
        "actual_combinations": len(actual),
        "successful_combinations": len(successful_expected),
        "success_rate_percentage": percentage(
            len(successful_expected),
            len(expected),
        ),
        "missing_combinations": missing,
        "unexpected_combinations": unexpected,
        "duplicate_combinations": duplicates,
        "planned_discovery_hourly_records": expected_hours,
        "planned_discovery_values": expected_values,
        "overall_metrics": overall,
        "city_metrics": city_metrics,
        "source_metrics": source_metrics,
        "period_metrics": period_metrics,
        "backfill_estimate": backfill,
        "discovery_sample_percentage_of_backfill": percentage(
            expected_values,
            backfill["potential_numeric_values"],
        ),
        "local_storage": {
            "historical_raw_files": len(list(RAW_DIR.glob("*.json"))),
            "historical_reports": len(list(REPORT_DIR.glob("*_historical_discovery.json"))),
        },
    }


def save_outputs(
    summary: dict[str, Any],
    rows: list[dict[str, Any]],
) -> None:
    """Save consolidated JSON and CSV reports."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = REPORT_DIR / "consolidated_historical_summary.json"
    csv_path = REPORT_DIR / "consolidated_historical_requests.csv"

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(
            summary,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )

    pd.DataFrame(rows).to_csv(
        csv_path,
        index=False,
        encoding="utf-8-sig",
    )

    print(f"\nJSON report: {json_path.relative_to(PROJECT_ROOT)}")
    print(f"CSV report: {csv_path.relative_to(PROJECT_ROOT)}")


def print_summary(summary: dict[str, Any]) -> None:
    """Print a human-readable historical coverage summary."""
    overall = summary["overall_metrics"]

    print("=" * 72)
    print("AIRSENSE BIH - CONSOLIDATED HISTORICAL DISCOVERY")
    print("=" * 72)

    print("\nCOVERAGE")

    print(f"Complete cities: {summary['complete_cities']}/{summary['expected_cities']}")

    print(
        f"Successful combinations: "
        f"{summary['successful_combinations']}/"
        f"{summary['expected_combinations']}"
    )

    print(f"Coverage complete: {summary['coverage_complete']}")

    print(f"Success rate: {summary['success_rate_percentage']}%")

    print(f"Missing combinations: {len(summary['missing_combinations'])}")

    print(f"Unexpected combinations: {len(summary['unexpected_combinations'])}")

    print(f"Duplicate combinations: {len(summary['duplicate_combinations'])}")

    print("\nOVERALL METRICS")

    for key, value in overall.items():
        if key not in ("quality_metrics", "latency"):
            print(f"{key}: {value}")

    print("\nQUALITY METRICS")

    for key, value in overall["quality_metrics"].items():
        print(f"{key}: {value}")

    print("\nSOURCE METRICS")

    for source, metrics in summary["source_metrics"].items():
        print(f"\n{source}")

        print(f"  Requests: {metrics['total_requests']}")

        print(f"  Hourly records: {metrics['returned_hourly_records']}")

        print(f"  Valid values: {metrics['valid_numeric_values']}")

        print(f"  Mean latency: {metrics['latency']['mean_ms']} ms")

        print(f"  Median latency: {metrics['latency']['median_ms']} ms")

    print("\nPERIOD METRICS")

    for period, metrics in summary["period_metrics"].items():
        print(f"\n{period}")
        print(f"  Requests: {metrics['total_requests']}")
        print(f"  Hourly records: {metrics['returned_hourly_records']}")
        print(f"  Valid values: {metrics['valid_numeric_values']}")

    print("\nPLANNED BACKFILL ESTIMATE")

    for key, value in summary["backfill_estimate"].items():
        print(f"{key}: {value}")

    print(
        f"Discovery sample percentage of backfill: "
        f"{summary['discovery_sample_percentage_of_backfill']}%"
    )

    print("\nLOCAL STORAGE")

    for key, value in summary["local_storage"].items():
        print(f"{key}: {value}")


def main() -> int:
    """Run historical discovery consolidation."""
    city_config = load_yaml(CONFIG_DIR / "cities.yaml")
    source_config = load_yaml(CONFIG_DIR / "sources.yaml")

    city_ids = [city["id"] for city in city_config["cities"]]

    source_variables = {
        source: source_config["sources"][source]["hourly_variables"]
        for source in HISTORICAL_SOURCES
    }

    latest_reports = load_latest_reports(REPORT_DIR)

    if not latest_reports:
        print(
            "No historical discovery reports found.",
            file=sys.stderr,
        )
        return 1

    unknown_cities = set(latest_reports) - set(city_ids)

    if unknown_cities:
        print(
            f"Unknown cities in reports: {sorted(unknown_cities)}",
            file=sys.stderr,
        )
        return 1

    rows = build_request_rows(latest_reports)

    summary = build_summary(
        rows,
        city_ids,
        source_variables,
    )

    save_outputs(summary, rows)
    print_summary(summary)

    return 0 if summary["coverage_complete"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
