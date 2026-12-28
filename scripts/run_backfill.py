"""Command-line entry point for historical backfill."""

import argparse
import sys

from airsense.orchestration.historical import historical_backfill


def main() -> int:
    """Parse arguments and execute the historical flow."""
    parser = argparse.ArgumentParser(description="Run AirSense historical backfill.")

    parser.add_argument(
        "--start-date",
        default="2024-01-01",
    )

    parser.add_argument(
        "--end-date",
        default="2025-12-31",
    )

    parser.add_argument(
        "--city",
        default=None,
    )

    parser.add_argument(
        "--force",
        action="store_true",
        help="Reload existing historical chunks.",
    )

    args = parser.parse_args()

    historical_backfill(
        start_date=args.start_date,
        end_date=args.end_date,
        city_id=args.city,
        force=args.force,
    )

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
