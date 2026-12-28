"""Compare CAMS modelled PM2.5 with OpenAQ observed measurements."""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scripts.probe_openaq import save_json
from scripts.probe_openaq_historical import (
    build_expected_timestamps,
    normalize_record,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

CAMS_RAW_DIR = PROJECT_ROOT / "data/raw/historical"
OPENAQ_REPORT_DIR = PROJECT_ROOT / "data/reports/openaq/historical"
OUTPUT_DIR = PROJECT_ROOT / "data/reports/comparison"

CITIES = ("sarajevo", "banja_luka")


def load_json(path: Path) -> dict:
    """Read a UTF-8 JSON document."""
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def latest_observed_report(city_id: str) -> dict:
    """Load the latest observed discovery report."""
    files = sorted(OPENAQ_REPORT_DIR.glob(f"*_{city_id}_observed_historical_discovery.json"))

    if not files:
        raise FileNotFoundError(f"Observed report missing for {city_id}.")

    summary = load_json(files[-1])

    if not summary["all_planned_periods_completed"]:
        raise ValueError(f"Incomplete observed discovery for {city_id}.")

    if len(summary["reports"]) != 4:
        raise ValueError(f"Expected four historical periods for {city_id}.")

    return summary


def load_observed(report: dict) -> pd.DataFrame:
    """Reconstruct valid observed records from raw responses."""
    records = []

    for request in report["request_reports"]:
        payload = load_json(PROJECT_ROOT / request["raw_file"])
        records.extend(payload["results"])

    expected = set(
        build_expected_timestamps(
            report["start_date"],
            report["end_date"],
        )
    )

    rows = [normalize_record(record) for record in records]

    counts = Counter(row["timestamp"] for row in rows if pd.notna(row["timestamp"]))

    valid_rows = [
        {
            "timestamp_utc": row["timestamp"],
            "observed_pm25": float(row["value"]),
        }
        for row in rows
        if (
            row["timestamp"] in expected
            and counts[row["timestamp"]] == 1
            and row["valid_value"]
            and row["interval_valid"]
            and row["parameter_valid"]
            and row["unit_valid"]
            and not row["has_source_flags"]
            and not row["unknown_flag_status"]
        )
    ]

    frame = pd.DataFrame(
        valid_rows,
        columns=["timestamp_utc", "observed_pm25"],
    )

    frame["timestamp_utc"] = pd.to_datetime(
        frame["timestamp_utc"],
        utc=True,
    )

    expected_count = report["quality"]["valid_unique_hours"]

    if len(frame) != expected_count:
        raise ValueError("Reconstructed observed count does not match the discovery report.")

    return frame


def load_cams(
    city_id: str,
    start_date: str,
    end_date: str,
) -> tuple[pd.DataFrame, Path]:
    """Find a CAMS response matching the city and UTC period."""
    expected = build_expected_timestamps(
        start_date,
        end_date,
    )

    matches = []

    for path in sorted(CAMS_RAW_DIR.rglob("*.json")):
        if city_id not in path.name.lower():
            continue

        payload = load_json(path)
        hourly = payload.get("hourly", {})

        if "pm2_5" not in hourly:
            continue

        timestamps = pd.DatetimeIndex(
            pd.to_datetime(
                hourly["time"],
                utc=True,
                errors="coerce",
                format="ISO8601",
            )
        )

        if not timestamps.equals(expected):
            continue

        matches.append((path, payload, timestamps))

    if not matches:
        raise FileNotFoundError(f"CAMS response missing for {city_id}: {start_date} to {end_date}")

    path, payload, timestamps = matches[-1]

    unit = payload.get("hourly_units", {}).get("pm2_5")

    if not isinstance(unit, str) or unit.strip().replace("µ", "μ") != "μg/m³":
        raise ValueError("Unexpected CAMS PM2.5 unit.")

    values = pd.to_numeric(
        pd.Series(payload["hourly"]["pm2_5"]),
        errors="coerce",
    )

    if len(values) != len(timestamps):
        raise ValueError("CAMS value count mismatch.")

    if not np.isfinite(values).all() or (values < 0).any():
        raise ValueError("Invalid CAMS concentrations.")

    frame = pd.DataFrame(
        {
            "timestamp_utc": timestamps,
            "modelled_pm25": values.to_numpy(),
        }
    )

    return frame, path


def calculate_metrics(frame: pd.DataFrame) -> dict[str, Any]:
    """Calculate agreement metrics for matched measurements."""
    if frame.empty:
        return {
            "matched_hours": 0,
            "mae": None,
            "rmse": None,
            "mean_bias": None,
            "pearson_r": None,
            "r2": None,
        }

    observed = frame["observed_pm25"].to_numpy(dtype=float)

    modelled = frame["modelled_pm25"].to_numpy(dtype=float)

    errors = modelled - observed

    residual_sum = float(np.sum(errors**2))

    total_sum = float(np.sum((observed - observed.mean()) ** 2))

    correlation = None

    if len(observed) > 1 and observed.std() > 0 and modelled.std() > 0:
        correlation = round(
            float(np.corrcoef(observed, modelled)[0, 1]),
            4,
        )

    return {
        "matched_hours": len(frame),
        "mae": round(float(np.mean(np.abs(errors))), 4),
        "rmse": round(float(np.sqrt(np.mean(errors**2))), 4),
        "mean_bias": round(float(errors.mean()), 4),
        "pearson_r": correlation,
        "r2": (round(1 - residual_sum / total_sum, 4) if total_sum > 0 else None),
        "observed_mean": round(float(observed.mean()), 4),
        "modelled_mean": round(float(modelled.mean()), 4),
    }


def main() -> int:
    """Compare all configured city-period combinations."""
    frames = []
    period_metrics = []
    source_files = []

    for city_id in CITIES:
        summary = latest_observed_report(city_id)

        for report in summary["reports"]:
            start_date = report["start_date"]
            end_date = report["end_date"]

            observed = load_observed(report)

            modelled, cams_path = load_cams(
                city_id,
                start_date,
                end_date,
            )

            matched = observed.merge(
                modelled,
                on="timestamp_utc",
                how="inner",
                validate="one_to_one",
            )

            if len(matched) != len(observed):
                raise ValueError("Some valid observations have no CAMS match.")

            matched["city_id"] = city_id
            matched["sensor_id"] = report["sensor_id"]
            matched["period_start"] = start_date
            matched["period_end"] = end_date

            matched["error"] = matched["modelled_pm25"] - matched["observed_pm25"]

            metrics = calculate_metrics(matched)

            period_metrics.append(
                {
                    "city_id": city_id,
                    "start_date": start_date,
                    "end_date": end_date,
                    **metrics,
                }
            )

            source_files.append(
                {
                    "city_id": city_id,
                    "start_date": start_date,
                    "end_date": end_date,
                    "cams_raw_file": str(cams_path.relative_to(PROJECT_ROOT)),
                    "openaq_raw_files": [
                        request["raw_file"] for request in report["request_reports"]
                    ],
                }
            )

            frames.append(matched)

    combined = pd.concat(
        frames,
        ignore_index=True,
    )

    if combined.duplicated(subset=["sensor_id", "timestamp_utc"]).any():
        raise ValueError("Duplicate sensor-hour pairs in comparison dataset.")

    city_metrics = []

    for city_id, group in combined.groupby("city_id"):
        city_metrics.append(
            {
                "city_id": city_id,
                **calculate_metrics(group),
            }
        )

    overall_metrics = calculate_metrics(combined)

    result = {
        "comparison": "CAMS versus OpenAQ observed PM2.5",
        "unit": "µg/m³",
        "alignment": "UTC hour-start timestamp",
        "comparison_type": "exploratory_agreement",
        "period_metrics": period_metrics,
        "city_metrics": city_metrics,
        "overall_metrics": overall_metrics,
        "source_files": source_files,
        "limitations": [
            "Four discontinuous historical sample periods.",
            "Two monitoring locations only.",
            "Station measurements and model grid cells have different spatial representativeness.",
            "Temporal aggregation conventions require further verification.",
            "Source-flagged observations are excluded.",
            "Missing observations are not imputed.",
            "Results are not ML forecasting metrics.",
        ],
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    combined.to_csv(
        OUTPUT_DIR / "matched_pm25_measurements.csv",
        index=False,
        encoding="utf-8-sig",
    )

    pd.DataFrame(period_metrics).to_csv(
        OUTPUT_DIR / "period_metrics.csv",
        index=False,
    )

    pd.DataFrame(city_metrics).to_csv(
        OUTPUT_DIR / "city_metrics.csv",
        index=False,
    )

    save_json(
        OUTPUT_DIR / "comparison_summary.json",
        result,
    )

    print("\nPERIOD METRICS")
    print(pd.DataFrame(period_metrics).to_string(index=False))

    print("\nCITY METRICS")
    print(pd.DataFrame(city_metrics).to_string(index=False))

    print("\nOVERALL METRICS")

    for key, value in overall_metrics.items():
        print(f"{key}: {value}")

    print(f"\nOutput directory: {OUTPUT_DIR}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
