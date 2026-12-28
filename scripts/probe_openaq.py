"""Probe OpenAQ API connectivity and initial data availability."""

import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Any

import httpx
import yaml
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = PROJECT_ROOT / "configs"
RAW_DIR = PROJECT_ROOT / "data" / "raw" / "openaq"
REPORT_DIR = PROJECT_ROOT / "data" / "reports" / "openaq"

LOGGER = logging.getLogger(__name__)

COUNTRY_ID = 132
COUNTRY_CODE = "BA"


class Settings(BaseSettings):
    """Load OpenAQ credentials and HTTP settings."""

    openaq_api_key: SecretStr = SecretStr("")
    http_timeout_seconds: float = 30.0

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML configuration file."""
    with path.open(encoding="utf-8") as file:
        return yaml.safe_load(file)


def save_json(
    path: Path,
    payload: Any,
) -> None:
    """Save a JSON payload locally."""
    path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            payload,
            file,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )


def inspect_response(
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Inspect the common OpenAQ response structure."""
    results = payload.get("results")
    metadata = payload.get("meta")

    results_valid = isinstance(results, list) and all(isinstance(item, dict) for item in results)

    metadata_valid = isinstance(metadata, dict)

    return {
        "schema_valid": (results_valid and metadata_valid),
        "result_count": (len(results) if results_valid else None),
        "metadata": (metadata if metadata_valid else None),
    }


def probe_endpoint(
    client: httpx.Client,
    name: str,
    endpoint: str,
    params: dict[str, Any],
    run_id: str,
) -> dict[str, Any]:
    """Execute and inspect a single OpenAQ request."""
    report = {
        "name": name,
        "endpoint": endpoint,
        "request_params": params,
        "requested_at_utc": (datetime.now(UTC).isoformat()),
        "status": "failed",
    }

    LOGGER.info(
        "Probing OpenAQ endpoint: %s",
        endpoint,
    )

    started = perf_counter()

    try:
        response = client.get(
            endpoint,
            params=params,
        )

        report["response_time_ms"] = round(
            (perf_counter() - started) * 1000,
            2,
        )

        report["http_status"] = response.status_code

        report["response_size_bytes"] = len(response.content)

        report["request_url"] = str(response.request.url)

        report["rate_limit_headers"] = {
            key: value
            for key, value in response.headers.items()
            if (
                "ratelimit" in key.lower()
                or "rate-limit" in key.lower()
                or key.lower() == "retry-after"
            )
        }

        response.raise_for_status()

        payload = response.json()

        if not isinstance(payload, dict):
            raise ValueError("Expected a JSON object.")

        raw_path = RAW_DIR / f"{run_id}_{name}.json"

        save_json(raw_path, payload)

        report["raw_file"] = raw_path.relative_to(PROJECT_ROOT).as_posix()

        inspection = inspect_response(payload)

        report["inspection"] = inspection

        report["status"] = "success" if inspection["schema_valid"] else "quality_warning"

    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code

        report["error"] = f"HTTP request failed: {status_code}"

        if status_code == 401:
            report["error_category"] = "authentication_failed"

        elif status_code == 403:
            report["error_category"] = "access_forbidden"

        elif status_code == 404:
            report["error_category"] = "resource_not_found"

        elif status_code == 429:
            report["error_category"] = "rate_limit_exceeded"

        elif status_code >= 500:
            report["error_category"] = "server_error"

        else:
            report["error_category"] = "http_error"

    except httpx.RequestError as exc:
        report["error"] = type(exc).__name__
        report["error_category"] = "network_error"

    except (ValueError, TypeError, OSError) as exc:
        report["error"] = type(exc).__name__
        report["error_category"] = "processing_error"

    return report


def print_report(
    report: dict[str, Any],
) -> None:
    """Print endpoint discovery results."""
    print("\n" + "-" * 72)
    print(f"Endpoint: {report['name']}")
    print(f"Status: {report['status']}")

    for field in (
        "http_status",
        "response_time_ms",
        "response_size_bytes",
        "raw_file",
        "error",
        "error_category",
    ):
        if field in report:
            print(f"{field}: {report[field]}")

    inspection = report.get("inspection")

    if inspection:
        print(f"Schema valid: {inspection['schema_valid']}")

        print(f"Returned results: {inspection['result_count']}")

        print(f"Pagination metadata: {inspection['metadata']}")

    rate_limits = report.get(
        "rate_limit_headers",
        {},
    )

    if rate_limits:
        print("Rate limit headers:")

        for key, value in rate_limits.items():
            print(f"  {key}: {value}")


def build_summary(
    reports: list[dict[str, Any]],
    run_id: str,
) -> dict[str, Any]:
    """Aggregate connectivity probe results."""
    successful = sum(report["status"] == "success" for report in reports)

    warnings = sum(report["status"] == "quality_warning" for report in reports)

    failed = sum(report["status"] == "failed" for report in reports)

    return {
        "run_id": run_id,
        "generated_at_utc": (datetime.now(UTC).isoformat()),
        "provider": "OpenAQ",
        "api_version": "v3",
        "country_code": COUNTRY_CODE,
        "country_id": COUNTRY_ID,
        "planned_requests": 4,
        "total_requests": len(reports),
        "successful_requests": successful,
        "requests_with_warnings": warnings,
        "failed_requests": failed,
        "all_requests_passed": (len(reports) == 4 and successful == 4),
        "reports": reports,
    }


def main() -> int:
    """Execute the initial OpenAQ discovery workflow."""
    logging.basicConfig(
        level=logging.INFO,
        format=("%(asctime)s | %(levelname)s | %(message)s"),
    )

    settings = Settings()

    api_key = settings.openaq_api_key.get_secret_value().strip()

    if not api_key:
        print(
            "OpenAQ API key is not configured.",
            file=sys.stderr,
        )

        return 1

    source_config = load_yaml(CONFIG_DIR / "sources.yaml")

    source = source_config["sources"]["openaq"]

    base_url = source["endpoint"].rstrip("/")

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")

    endpoints = [
        (
            "countries",
            "/countries",
            {"limit": 1},
        ),
        (
            "bosnia_and_herzegovina",
            f"/countries/{COUNTRY_ID}",
            {},
        ),
        (
            "locations_sample",
            "/locations",
            {
                "countries_id": COUNTRY_ID,
                "limit": 10,
                "page": 1,
            },
        ),
        (
            "licenses_sample",
            "/licenses",
            {
                "limit": 10,
                "page": 1,
            },
        ),
    ]

    reports = []

    with httpx.Client(
        base_url=base_url,
        timeout=settings.http_timeout_seconds,
        headers={
            "X-API-Key": api_key,
            "Accept": "application/json",
            "User-Agent": "AirSense-BiH/0.1.0",
        },
    ) as client:
        for name, endpoint, params in endpoints:
            report = probe_endpoint(
                client,
                name,
                endpoint,
                params,
                run_id,
            )

            reports.append(report)

            print_report(report)

            if report.get("http_status") in (
                401,
                403,
                429,
            ):
                LOGGER.warning(
                    "Stopping probe after HTTP %s.",
                    report["http_status"],
                )

                break

    summary = build_summary(
        reports,
        run_id,
    )

    report_path = REPORT_DIR / f"{run_id}_openaq_discovery.json"

    save_json(report_path, summary)

    print("\n" + "=" * 72)
    print("AIRSENSE BIH - OPENAQ DISCOVERY")
    print("=" * 72)

    for key, value in summary.items():
        if key != "reports":
            print(f"{key}: {value}")

    print(f"\nReport saved: {report_path.relative_to(PROJECT_ROOT)}")

    return 0 if summary["all_requests_passed"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    raise SystemExit(main())
