"""Consolidate local API discovery reports into reproducible summaries."""

import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median
from typing import Any

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
REPORT_DIR = PROJECT_ROOT / "data" / "reports"
RAW_DIR = PROJECT_ROOT / "data" / "raw"


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML configuration file."""
    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def load_latest_reports(
    report_dir: Path,
) -> dict[str, dict[str, Any]]:
    """Select the latest discovery report for each city."""
    latest_reports: dict[str, dict[str, Any]] = {}

    for path in sorted(report_dir.glob("*_discovery.json")):
        with path.open(encoding="utf-8") as file:
            report = json.load(file)

        city = report["city"]
        current = latest_reports.get(city)

        if current is None or report["run_id"] > current["run_id"]:
            report["report_file"] = str(path.relative_to(PROJECT_ROOT))
            latest_reports[city] = report

    return latest_reports


def build_source_rows(
    latest_reports: dict[str, dict[str, Any]],
    cities: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Flatten discovery reports into city-source records."""
    rows = []

    for city_name, city_report in sorted(latest_reports.items()):
        city_config = cities[city_name]

        for report in city_report["reports"]:
            inspection = report.get("inspection", {})
            metadata = report.get("response_metadata", {})
            variables = inspection.get("variables", {})

            available_variables = [
                variable for variable in variables.values() if variable.get("available", False)
            ]

            missing_values = sum(
                variable.get("missing_count", 0) for variable in available_variables
            )

            invalid_values = sum(
                variable.get("invalid_numeric_count", 0) for variable in available_variables
            )

            value_count = sum(variable["value_count"] for variable in available_variables)

            rows.append(
                {
                    "city_id": city_config["id"],
                    "city": city_name,
                    "source": report["source"],
                    "data_type": report["data_type"],
                    "status": report["status"],
                    "http_status": report.get("http_status"),
                    "response_time_ms": report.get("response_time_ms"),
                    "response_size_bytes": report.get("response_size_bytes"),
                    "requested_latitude": city_config["latitude"],
                    "requested_longitude": city_config["longitude"],
                    "returned_latitude": metadata.get("latitude"),
                    "returned_longitude": metadata.get("longitude"),
                    "timezone": metadata.get("timezone"),
                    "utc_offset_seconds": metadata.get("utc_offset_seconds"),
                    "hourly_records": inspection.get("row_count", 0),
                    "first_timestamp": inspection.get("first_timestamp"),
                    "last_timestamp": inspection.get("last_timestamp"),
                    "missing_hours": inspection.get("missing_hours"),
                    "duplicate_timestamps": inspection.get("duplicate_timestamps"),
                    "invalid_timestamps": inspection.get("invalid_timestamps"),
                    "irregular_intervals": inspection.get("irregular_intervals"),
                    "schema_valid": inspection.get("schema_valid"),
                    "chronological_order": inspection.get("chronological_order"),
                    "available_variables": len(available_variables),
                    "value_count": value_count,
                    "missing_values": missing_values,
                    "invalid_values": invalid_values,
                    "valid_numeric_values": (value_count - missing_values - invalid_values),
                    "run_id": city_report["run_id"],
                    "raw_file": report.get("raw_file"),
                    "report_file": city_report["report_file"],
                }
            )

    return rows


def calculate_latency(
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Calculate descriptive latency statistics."""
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


def build_summary(
    rows: list[dict[str, Any]],
    cities: dict[str, dict[str, Any]],
    enabled_sources: list[str],
) -> dict[str, Any]:
    """Calculate coverage, quality, and source-level metrics."""
    expected_pairs = {(city, source) for city in cities for source in enabled_sources}

    pair_counts = Counter((row["city"], row["source"]) for row in rows)

    actual_pairs = set(pair_counts)

    missing_pairs = sorted(expected_pairs - actual_pairs)
    unexpected_pairs = sorted(actual_pairs - expected_pairs)

    duplicate_pairs = sorted(pair for pair, count in pair_counts.items() if count > 1)

    successful_pairs = {(row["city"], row["source"]) for row in rows if row["status"] == "success"}

    status_counts = Counter(row["status"] for row in rows)

    expected_count = len(expected_pairs)
    successful_count = len(successful_pairs & expected_pairs)

    source_metrics = {}

    for source in enabled_sources:
        source_rows = [row for row in rows if row["source"] == source]

        source_metrics[source] = {
            "city_count": len({row["city"] for row in source_rows}),
            "successful_requests": sum(row["status"] == "success" for row in source_rows),
            "hourly_records": sum(row["hourly_records"] for row in source_rows),
            "value_count": sum(row["value_count"] for row in source_rows),
            "missing_values": sum(row["missing_values"] for row in source_rows),
            "invalid_values": sum(row["invalid_values"] for row in source_rows),
            "latency": calculate_latency(source_rows),
        }

    quality_fields = [
        "missing_hours",
        "duplicate_timestamps",
        "invalid_timestamps",
        "irregular_intervals",
    ]

    quality_metrics = {}

    for field in quality_fields:
        quality_metrics[field] = sum(row[field] for row in rows if row[field] is not None)

        quality_metrics[f"{field}_unchecked"] = sum(row[field] is None for row in rows)

    complete_cities = [
        city
        for city in sorted(cities)
        if all((city, source) in successful_pairs for source in enabled_sources)
    ]

    coverage_complete = (
        not missing_pairs
        and not unexpected_pairs
        and not duplicate_pairs
        and successful_count == expected_count
    )

    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "selection_policy": "latest_report_per_city",
        "coverage_complete": coverage_complete,
        "expected_cities": len(cities),
        "discovered_cities": len({row["city"] for row in rows}),
        "complete_cities": len(complete_cities),
        "expected_combinations": expected_count,
        "actual_combinations": len(actual_pairs),
        "successful_combinations": successful_count,
        "success_rate_percentage": round(successful_count / expected_count * 100, 2)
        if expected_count
        else None,
        "status_counts": dict(status_counts),
        "missing_combinations": missing_pairs,
        "unexpected_combinations": unexpected_pairs,
        "duplicate_combinations": duplicate_pairs,
        "total_hourly_records": sum(row["hourly_records"] for row in rows),
        "total_value_count": sum(row["value_count"] for row in rows),
        "total_valid_numeric_values": sum(row["valid_numeric_values"] for row in rows),
        "total_missing_values": sum(row["missing_values"] for row in rows),
        "total_invalid_values": sum(row["invalid_values"] for row in rows),
        "schema_valid_count": sum(row["schema_valid"] is True for row in rows),
        "quality_metrics": quality_metrics,
        "overall_latency": calculate_latency(rows),
        "source_metrics": source_metrics,
        "local_storage": {
            "raw_json_files": len(list(RAW_DIR.glob("*.json"))),
            "discovery_reports": len(list(REPORT_DIR.glob("*_discovery.json"))),
        },
    }


def save_outputs(
    summary: dict[str, Any],
    rows: list[dict[str, Any]],
) -> None:
    """Persist consolidated JSON and CSV reports."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    json_path = REPORT_DIR / "consolidated_summary.json"
    csv_path = REPORT_DIR / "consolidated_sources.csv"

    with json_path.open("w", encoding="utf-8") as file:
        json.dump(
            summary,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )

    dataframe = pd.DataFrame(rows)

    dataframe.to_csv(
        csv_path,
        index=False,
        encoding="utf-8-sig",
    )

    print(f"\nJSON report: {json_path.relative_to(PROJECT_ROOT)}")
    print(f"CSV report: {csv_path.relative_to(PROJECT_ROOT)}")


def print_summary(summary: dict[str, Any]) -> None:
    """Display consolidated discovery metrics."""
    print("\n" + "=" * 80)
    print("AIRSENSE BIH — CONSOLIDATED SOURCE DISCOVERY")
    print("=" * 80)

    print(f"Complete cities: {summary['complete_cities']}/{summary['expected_cities']}")

    print(
        f"Successful combinations: "
        f"{summary['successful_combinations']}"
        f"/{summary['expected_combinations']}"
    )

    print(f"Coverage complete: {summary['coverage_complete']}")
    print(f"Success rate: {summary['success_rate_percentage']}%")
    print(f"Hourly records: {summary['total_hourly_records']}")
    print(f"Total values: {summary['total_value_count']}")
    print(f"Valid numeric values: {summary['total_valid_numeric_values']}")
    print(f"Missing values: {summary['total_missing_values']}")
    print(f"Invalid values: {summary['total_invalid_values']}")
    print(f"Valid schemas: {summary['schema_valid_count']}")

    print("\nTIMESTAMP QUALITY")
    print("-" * 80)

    for key, value in summary["quality_metrics"].items():
        print(f"{key}: {value}")

    print("\nSOURCE METRICS")
    print("-" * 80)

    for source, metrics in summary["source_metrics"].items():
        print(f"\n{source}")
        print(f"  Cities: {metrics['city_count']}")
        print(f"  Records: {metrics['hourly_records']}")
        print(f"  Values: {metrics['value_count']}")
        print(f"  Mean latency: {metrics['latency']['mean_ms']} ms")
        print(f"  Median latency: {metrics['latency']['median_ms']} ms")

    print("\nLOCAL STORAGE")
    print("-" * 80)

    for key, value in summary["local_storage"].items():
        print(f"{key}: {value}")


def main() -> int:
    """Run the source discovery consolidation workflow."""
    city_config = load_yaml(CONFIG_DIR / "cities.yaml")
    source_config = load_yaml(CONFIG_DIR / "sources.yaml")

    cities = {city["name"]: city for city in city_config["cities"]}

    enabled_sources = [
        name for name, config in source_config["sources"].items() if config.get("enabled", False)
    ]

    latest_reports = load_latest_reports(REPORT_DIR)

    if not latest_reports:
        print("No discovery reports found.", file=sys.stderr)
        return 1

    unknown_cities = set(latest_reports) - set(cities)

    if unknown_cities:
        print(
            f"Unknown cities in reports: {sorted(unknown_cities)}",
            file=sys.stderr,
        )
        return 1

    rows = build_source_rows(latest_reports, cities)
    summary = build_summary(rows, cities, enabled_sources)

    save_outputs(summary, rows)
    print_summary(summary)

    return 0 if summary["coverage_complete"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
