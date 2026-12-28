"""Persistent execution tracking for ingestion pipelines."""

from datetime import UTC, datetime

from airsense.db.models import PipelineRun
from airsense.db.session import session_scope


def start_run(
    flow_name: str,
    details: dict | None = None,
    external_run_id: str | None = None,
) -> int:
    """Register a new pipeline execution."""
    with session_scope() as session:
        run = PipelineRun(
            flow_name=flow_name,
            external_run_id=external_run_id,
            status="running",
            started_at=datetime.now(UTC),
            rows_received=0,
            rows_loaded=0,
            rows_rejected=0,
            details=details or {},
        )

        session.add(run)
        session.flush()

        return run.id


def finish_run(
    run_id: int,
    status: str,
    rows_received: int = 0,
    rows_loaded: int = 0,
    rows_rejected: int = 0,
    details: dict | None = None,
    error_message: str | None = None,
) -> None:
    """Persist the final status and metrics of an execution."""
    if status not in {"success", "failed", "partial"}:
        raise ValueError(f"Invalid final status: {status}")

    with session_scope() as session:
        run = session.get(PipelineRun, run_id)

        if run is None:
            raise ValueError(f"Pipeline run not found: {run_id}")

        run.status = status
        run.finished_at = datetime.now(UTC)
        run.rows_received = rows_received
        run.rows_loaded = rows_loaded
        run.rows_rejected = rows_rejected
        run.details = {
            **run.details,
            **(details or {}),
        }
        run.error_message = error_message
