"""Historical anomaly detection endpoints."""

from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Annotated

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from airsense.api.routes.analytics import CityID, validate_period

router = APIRouter(tags=["Anomaly Detection"])

PROJECT_ROOT = Path(__file__).resolve().parents[4]

ANOMALY_PATH = PROJECT_ROOT / "artifacts" / "metrics" / "anomaly_scores.csv.gz"


@lru_cache(maxsize=1)
def load_anomaly_scores(
    path: Path,
    modified_at: int,
) -> pd.DataFrame:
    """Cache anomaly results until the artifact changes."""
    frame = pd.read_csv(path)

    frame["timestamp_utc"] = pd.to_datetime(
        frame["timestamp_utc"],
        utc=True,
    )

    return frame


def get_anomaly_scores() -> pd.DataFrame:
    """Load final anomaly detection results."""
    if not ANOMALY_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Final anomaly results are unavailable.",
        )

    try:
        return load_anomaly_scores(
            ANOMALY_PATH,
            ANOMALY_PATH.stat().st_mtime_ns,
        )

    except (OSError, ValueError, KeyError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Anomaly results could not be loaded.",
        ) from exc


@router.get("/cities/{city_id}/anomalies")
def anomalies(
    city_id: CityID,
    start_date: date = date(2025, 1, 1),
    end_date: date = date(2025, 12, 31),
    flagged_only: bool = True,
    limit: Annotated[int, Query(ge=1, le=10000)] = 10000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Return historical anomaly candidates for one city."""
    validate_period(start_date, end_date)

    frame = get_anomaly_scores()

    start = pd.Timestamp(start_date, tz="UTC")

    end = pd.Timestamp(
        end_date + timedelta(days=1),
        tz="UTC",
    )

    selected = frame.loc[
        (frame["city_id"] == city_id)
        & (frame["timestamp_utc"] >= start)
        & (frame["timestamp_utc"] < end)
    ].copy()

    if flagged_only:
        selected = selected.loc[selected["combined_anomaly"]]

    selected = selected.sort_values("timestamp_utc")

    total = len(selected)

    selected = selected.iloc[offset : offset + limit]

    records = selected.astype(object).where(pd.notna(selected), None).to_dict(orient="records")

    return {
        "city_id": city_id,
        "count": len(records),
        "total_matching_records": total,
        "offset": offset,
        "has_more": offset + len(records) < total,
        "flagged_only": flagged_only,
        "interpretation": ("Unsupervised anomaly candidates, not verified pollution incidents."),
        "records": records,
    }
