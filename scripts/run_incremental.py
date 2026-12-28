"""Command-line interface for incremental ingestion."""

import argparse
import sys

from airsense.orchestration.incremental import (
    incremental_ingestion,
)


def main() -> int:
    """Execute incremental ingestion or inspect its plan."""
    parser = argparse.ArgumentParser(description="Run AirSense incremental ingestion.")

    parser.add_argument(
        "--start-date",
        default="2026-01-01",
    )

    parser.add_argument(
        "--end-date",
        default=None,
    )

    parser.add_argument(
        "--city",
        default=None,
    )

    parser.add_argument(
        "--lag-days",
        type=int,
        default=10,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
    )

    args = parser.parse_args()

    incremental_ingestion(
        start_date=args.start_date,
        end_date=args.end_date,
        city_id=args.city,
        lag_days=args.lag_days,
        dry_run=args.dry_run,
    )

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
