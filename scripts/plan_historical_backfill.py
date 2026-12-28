"""Generate a historical backfill execution plan without API requests."""

import calendar
import json
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "historical"


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML configuration file."""
    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def generate_monthly_chunks(
    start_date: str,
    end_date: str,
) -> list[tuple[str, str]]:
    """Split an inclusive date range into calendar-month chunks."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    if end < start:
        raise ValueError("End date cannot precede start date.")

    chunks = []
    current = start

    while current <= end:
        last_day = calendar.monthrange(
            current.year,
            current.month,
        )[1]

        month_end = date(
            current.year,
            current.month,
            last_day,
        )

        chunk_end = min(month_end, end)

        chunks.append(
            (
                current.isoformat(),
                chunk_end.isoformat(),
            )
        )

        current = chunk_end + timedelta(days=1)

    return chunks


def calculate_hours(
    start_date: str,
    end_date: str,
) -> int:
    """Calculate the number of hours in an inclusive UTC date range."""
    start = date.fromisoformat(start_date)
    end = date.fromisoformat(end_date)

    if end < start:
        raise ValueError("End date cannot precede start date.")

    return ((end - start).days + 1) * 24


def build_backfill_plan(
    cities: list[dict[str, Any]],
    sources: dict[str, Any],
    backfill_config: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generate deterministic historical ingestion tasks."""
    config = backfill_config["backfill"]

    if config["timezone"] != "UTC":
        raise ValueError("Historical backfill requires UTC.")

    if config["frequency"] != "hourly":
        raise ValueError("Only hourly backfill is supported.")

    if config["chunk_strategy"] != "calendar_month":
        raise ValueError("Unsupported chunk strategy.")

    if config["city_selection"] != "all_configured":
        raise ValueError("Unsupported city selection.")

    if not cities:
        raise ValueError("No cities configured.")

    city_ids = [city["id"] for city in cities]

    if len(city_ids) != len(set(city_ids)):
        raise ValueError("Duplicate city identifiers.")

    chunks = generate_monthly_chunks(
        config["start_date"],
        config["end_date"],
    )

    enabled_sources = {
        name: settings
        for name, settings in config["sources"].items()
        if settings.get("enabled", False)
    }

    if not enabled_sources:
        raise ValueError("No historical sources enabled.")

    tasks = []

    for city in sorted(cities, key=lambda item: item["id"]):
        for source_name, settings in sorted(enabled_sources.items()):
            source = sources[source_name]

            if not source.get("enabled", False):
                raise ValueError(f"Source is disabled: {source_name}")

            variables = source["hourly_variables"]

            if not variables:
                raise ValueError(f"No variables configured: {source_name}")

            if len(variables) != len(set(variables)):
                raise ValueError(f"Duplicate variables: {source_name}")

            for start_date, end_date in chunks:
                expected_hours = calculate_hours(
                    start_date,
                    end_date,
                )

                task_id = f"{city['id']}__{source_name}__{start_date}__{end_date}"

                tasks.append(
                    {
                        "task_id": task_id,
                        "city_id": city["id"],
                        "city": city["name"],
                        "latitude": city["latitude"],
                        "longitude": city["longitude"],
                        "source": source_name,
                        "data_type": settings["data_type"],
                        "endpoint": source["endpoint"],
                        "domain": settings.get("domain"),
                        "model": settings.get("model"),
                        "timezone": config["timezone"],
                        "start_date": start_date,
                        "end_date": end_date,
                        "hourly_variables": list(variables),
                        "variable_count": len(variables),
                        "expected_hours": expected_hours,
                        "expected_values": (expected_hours * len(variables)),
                        "status": "planned",
                    }
                )

    return tasks


def build_plan_summary(
    tasks: list[dict[str, Any]],
    backfill_config: dict[str, Any],
) -> dict[str, Any]:
    """Summarize the theoretical backfill workload."""
    config = backfill_config["backfill"]

    task_ids = [task["task_id"] for task in tasks]

    if len(task_ids) != len(set(task_ids)):
        raise ValueError("Duplicate backfill task identifiers.")

    cities = sorted({task["city_id"] for task in tasks})

    sources = sorted({task["source"] for task in tasks})

    hours_per_city = calculate_hours(
        config["start_date"],
        config["end_date"],
    )

    source_metrics = {}

    for source in sources:
        source_tasks = [task for task in tasks if task["source"] == source]

        source_metrics[source] = {
            "planned_requests": len(source_tasks),
            "expected_hourly_records": sum(task["expected_hours"] for task in source_tasks),
            "expected_values": sum(task["expected_values"] for task in source_tasks),
        }

    return {
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "backfill_name": config["name"],
        "execution_mode": "dry_run",
        "start_date": config["start_date"],
        "end_date": config["end_date"],
        "timezone": config["timezone"],
        "chunk_strategy": config["chunk_strategy"],
        "city_count": len(cities),
        "source_count": len(sources),
        "chunks_per_city_source": len(
            generate_monthly_chunks(
                config["start_date"],
                config["end_date"],
            )
        ),
        "hours_per_city": hours_per_city,
        "planned_requests": len(tasks),
        "unique_task_ids": len(set(task_ids)),
        "expected_source_hourly_records": sum(task["expected_hours"] for task in tasks),
        "potential_city_hour_rows": (hours_per_city * len(cities)),
        "expected_numeric_values": sum(task["expected_values"] for task in tasks),
        "executed_requests": 0,
        "availability_verified": False,
        "source_metrics": source_metrics,
    }


def save_plan(
    tasks: list[dict[str, Any]],
    summary: dict[str, Any],
) -> None:
    """Save the planned workload as JSON and CSV."""
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    plan_path = REPORT_DIR / "historical_backfill_plan.json"

    summary_path = REPORT_DIR / "historical_backfill_plan_summary.json"

    csv_path = REPORT_DIR / "historical_backfill_plan.csv"

    for path, payload in (
        (plan_path, tasks),
        (summary_path, summary),
    ):
        with path.open("w", encoding="utf-8") as file:
            json.dump(
                payload,
                file,
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )

    frame = pd.DataFrame(tasks)

    frame["hourly_variables"] = frame["hourly_variables"].apply(",".join)

    frame.to_csv(
        csv_path,
        index=False,
        encoding="utf-8-sig",
    )

    for path in (plan_path, summary_path, csv_path):
        print(f"Saved: {path.relative_to(PROJECT_ROOT)}")


def main() -> int:
    """Generate the historical backfill plan."""
    city_config = load_yaml(CONFIG_DIR / "cities.yaml")

    source_config = load_yaml(CONFIG_DIR / "sources.yaml")

    backfill_config = load_yaml(CONFIG_DIR / "backfill.yaml")

    tasks = build_backfill_plan(
        city_config["cities"],
        source_config["sources"],
        backfill_config,
    )

    summary = build_plan_summary(
        tasks,
        backfill_config,
    )

    save_plan(tasks, summary)

    print("\n" + "=" * 72)
    print("AIRSENSE BIH - HISTORICAL BACKFILL PLAN")
    print("=" * 72)

    for key, value in summary.items():
        if key != "source_metrics":
            print(f"{key}: {value}")

    print("\nSOURCE METRICS")

    for source, metrics in summary["source_metrics"].items():
        print(f"\n{source}")

        for key, value in metrics.items():
            print(f"  {key}: {value}")

    print("\nNo API requests were executed.")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
