"""Prepare and inspect the historical forecasting dataset."""

import argparse
import json
import sys
from pathlib import Path

from airsense.ml.dataset import load_historical_dataset
from airsense.ml.evaluation import chronological_split
from airsense.ml.features import (
    FEATURE_COLUMNS,
    TARGET_COLUMN,
    build_features,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "data/processed"
EXPECTED_CITIES = 10
EXPECTED_HOURS_PER_CITY = 17544


def main() -> int:
    """Prepare reproducible forecasting data."""
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--allow-partial",
        action="store_true",
    )

    args = parser.parse_args()

    raw = load_historical_dataset()

    city_counts = raw.groupby("city_id").size()

    complete = len(city_counts) == EXPECTED_CITIES and city_counts.eq(EXPECTED_HOURS_PER_CITY).all()

    print("\nRAW DATASET COVERAGE")
    print(city_counts.to_string())

    if not complete and not args.allow_partial:
        raise RuntimeError(
            "Historical backfill is incomplete. Wait for completion or use --allow-partial."
        )

    features = build_features(raw)

    splits = chronological_split(features)

    summary = {
        "complete_historical_dataset": bool(complete),
        "raw_records": len(raw),
        "feature_records": len(features),
        "removed_records": len(raw) - len(features),
        "cities": int(features["city_id"].nunique()),
        "feature_count": len(FEATURE_COLUMNS),
        "target": TARGET_COLUMN,
        "forecast_horizon_hours": 24,
        "splits": {},
    }

    for name, split in splits.items():
        summary["splits"][name] = {
            "records": len(split),
            "cities": int(split["city_id"].nunique()),
            "first_origin": str(split["timestamp_utc"].min()),
            "last_origin": str(split["timestamp_utc"].max()),
            "last_target": str(split["target_timestamp_utc"].max()),
        }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    suffix = "" if complete else "_partial"

    dataset_path = OUTPUT_DIR / f"forecasting_dataset{suffix}.csv.gz"

    summary_path = OUTPUT_DIR / f"forecasting_summary{suffix}.json"

    features.to_csv(
        dataset_path,
        index=False,
        compression="gzip",
    )

    summary_path.write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8",
    )

    print("\nML DATASET SUMMARY")
    print(json.dumps(summary, indent=2))
    print(f"\nDataset saved: {dataset_path}")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
