"""Forecasting metrics and explainability endpoints."""

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter(tags=["Model Intelligence"])

PROJECT_ROOT = Path(__file__).resolve().parents[4]
METRICS_DIR = PROJECT_ROOT / "artifacts" / "metrics"


def read_report(filename: str) -> dict:
    """Read a trusted local model report."""
    path = METRICS_DIR / filename

    if not path.is_file():
        raise HTTPException(
            status_code=503,
            detail="Requested model artifact is not available.",
        )

    try:
        report = json.loads(path.read_text(encoding="utf-8"))

    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Requested model artifact could not be read.",
        ) from exc

    if not isinstance(report, dict):
        raise HTTPException(
            status_code=503,
            detail="Invalid model report.",
        )

    return report


@router.get("/models/metrics")
def model_metrics() -> dict:
    """Return final forecasting evaluation metrics."""
    return read_report("forecasting_metrics.json")


@router.get("/models/explainability")
def model_explainability() -> dict:
    """Return final forecasting model explanations."""
    return read_report("explainability_summary.json")


@router.get("/models/anomaly-summary")
def anomaly_summary() -> dict:
    """Return final anomaly detection statistics."""
    return read_report("anomaly_summary.json")
