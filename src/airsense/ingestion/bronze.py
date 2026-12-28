"""Persist raw API responses with deterministic deduplication."""

import hashlib
import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from airsense.db.models import RawResponse
from airsense.db.session import session_scope


def canonical_hash(value) -> str:
    """Generate a deterministic SHA-256 hash."""
    serialized = json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def store_raw_response(
    source_id: str,
    city_id: str,
    start_date: str,
    end_date: str,
    endpoint: str,
    params: dict,
    response: dict,
) -> int:
    """Store a raw payload or return its existing identifier."""
    fingerprint = canonical_hash(
        {
            "source_id": source_id,
            "city_id": city_id,
            "start_date": start_date,
            "end_date": end_date,
            "endpoint": endpoint,
            "params": params,
        }
    )

    payload_hash = canonical_hash(response["payload"])

    values = {
        "source_id": source_id,
        "city_id": city_id,
        "start_date": date.fromisoformat(start_date),
        "end_date": date.fromisoformat(end_date),
        "endpoint": endpoint,
        "request_params": params,
        "request_fingerprint": fingerprint,
        "payload_hash": payload_hash,
        "payload": response["payload"],
        "http_status": response["http_status"],
        "response_time_ms": response.get("response_time_ms"),
        "response_size_bytes": response.get("response_size_bytes"),
        "retrieved_at": response["retrieved_at"],
    }

    statement = (
        insert(RawResponse)
        .values(**values)
        .on_conflict_do_nothing(constraint="uq_raw_request_payload")
        .returning(RawResponse.id)
    )

    with session_scope() as session:
        raw_id = session.scalar(statement)

        if raw_id is None:
            raw_id = session.scalar(
                select(RawResponse.id).where(
                    RawResponse.request_fingerprint == fingerprint,
                    RawResponse.payload_hash == payload_hash,
                )
            )

        if raw_id is None:
            raise RuntimeError("Unable to resolve raw response identifier.")

    return raw_id
