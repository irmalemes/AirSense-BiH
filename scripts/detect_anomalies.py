"""Run historical pollution anomaly detection."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import joblib

from airsense.ml.anomalies import (
    ANOMALY_FEATURES,
    CONTAMINATION,
    ROLLING_WINDOW,
    Z_SCORE_THRESHOLD,
    detect_city_anomalies,
    summarize_anomalies,
)
from airsense.ml.dataset import load_historical_dataset

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = PROJECT_ROOT / "artifacts"


def main() -> int:
    """Detect and summarize historical anomaly candidates."""
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--allow-partial",
        action="store_true",
    )

    args = parser.parse_args()

    raw = load_historical_dataset()

    counts = raw.groupby("city_id").size()

    complete = len(counts) == 10 and counts.eq(17544).all()

    if not complete and not args.allow_partial:
        raise RuntimeError("Complete historical dataset required.")

    if not complete:
        complete_cities = counts[counts == 17544].index

        raw = raw.loc[raw["city_id"].isin(complete_cities)].copy()

    if raw.empty:
        raise RuntimeError("No complete cities available.")

    results, models = detect_city_anomalies(raw)

    summary = {
        "created_at_utc": (datetime.now(UTC).isoformat()),
        "development_only": not bool(complete),
        "cities": int(results["city_id"].nunique()),
        "reference_period": "2024",
        "evaluation_period": "2025",
        "rolling_window_hours": ROLLING_WINDOW,
        "z_score_threshold": Z_SCORE_THRESHOLD,
        "contamination": CONTAMINATION,
        "isolation_features": list(ANOMALY_FEATURES),
        "overall": summarize_anomalies(results),
        "per_city": {},
        "interpretation": ("Unsupervised anomaly candidates, not verified pollution incidents."),
    }

    for city_id, city in results.groupby(
        "city_id",
        sort=True,
    ):
        summary["per_city"][city_id] = summarize_anomalies(city)

    suffix = "" if complete else "_partial"

    metrics_dir = ARTIFACT_DIR / "metrics"
    models_dir = ARTIFACT_DIR / "models"

    metrics_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    models_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    results.to_csv(
        metrics_dir / f"anomaly_scores{suffix}.csv.gz",
        index=False,
        compression="gzip",
    )

    report_path = metrics_dir / f"anomaly_summary{suffix}.json"

    report_path.write_text(
        json.dumps(
            summary,
            indent=2,
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    if complete:
        joblib.dump(
            {
                "models": models,
                "features": list(ANOMALY_FEATURES),
                "reference_period": "2024",
            },
            models_dir / "anomaly_detectors.joblib",
            compress=3,
        )

    print("\nANOMALY DETECTION SUMMARY")

    print(json.dumps(summary, indent=2))

    print(f"\nReport saved: {report_path}")

    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
