"""HTTP client with controlled retries for environmental APIs."""

from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from time import perf_counter, sleep

import httpx

from airsense.core.config import get_settings

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}


def retry_delay(response, fallback: float) -> float:
    """Respect numeric and HTTP-date Retry-After headers."""
    if response is None:
        return fallback

    value = response.headers.get("Retry-After")

    if not value:
        return fallback

    try:
        return max(fallback, float(value))
    except ValueError:
        pass

    try:
        retry_at = parsedate_to_datetime(value)

        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)

        seconds = (retry_at - datetime.now(UTC)).total_seconds()

        return max(fallback, seconds)
    except (ValueError, TypeError, OverflowError):
        return fallback


def fetch_json(
    endpoint: str,
    params: dict,
    timeout: float | None = None,
    max_retries: int | None = None,
) -> dict:
    """Fetch a JSON response and preserve retrieval metadata."""
    settings = get_settings()

    retries = settings.http_max_retries if max_retries is None else max_retries

    request_timeout = settings.http_timeout_seconds if timeout is None else timeout

    if retries < 0:
        raise ValueError("Retries cannot be negative.")

    with httpx.Client(
        timeout=request_timeout,
        headers={
            "Accept": "application/json",
            "User-Agent": "AirSense-BiH/0.1.0",
        },
    ) as client:
        for attempt in range(retries + 1):
            response = None

            try:
                started = perf_counter()

                response = client.get(
                    endpoint,
                    params=params,
                )

                elapsed = (perf_counter() - started) * 1000

                response.raise_for_status()

                payload = response.json()

                if not isinstance(payload, dict):
                    raise ValueError("Expected a JSON object.")

                return {
                    "payload": payload,
                    "http_status": response.status_code,
                    "response_time_ms": round(elapsed, 3),
                    "response_size_bytes": len(response.content),
                    "retrieved_at": datetime.now(UTC),
                    "attempts": attempt + 1,
                }

            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in RETRYABLE_STATUS_CODES or attempt == retries:
                    raise

            except httpx.TransportError:
                if attempt == retries:
                    raise

            fallback = settings.http_retry_backoff_seconds * (2**attempt)

            sleep(retry_delay(response, fallback))

    raise RuntimeError("HTTP retry loop exhausted.")
