"""Unit tests for OpenAQ connectivity and response validation."""

import json

import httpx
import pytest
from scripts import probe_openaq as probe
from scripts.probe_openaq import (
    Settings,
    build_summary,
    inspect_response,
    probe_endpoint,
    save_json,
)

RUN_ID = "20260101T000000000000Z"


@pytest.fixture
def valid_payload():
    """Return a synthetic OpenAQ response."""
    return {
        "meta": {
            "page": 1,
            "limit": 10,
            "found": 1,
        },
        "results": [
            {
                "id": 132,
                "code": "BA",
                "name": "Bosnia and Herzegovina",
            }
        ],
    }


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Prevent tests from modifying real discovery files."""
    monkeypatch.setattr(probe, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(probe, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(probe, "REPORT_DIR", tmp_path / "reports")


def test_valid_response(valid_payload):
    result = inspect_response(valid_payload)

    assert result["schema_valid"] is True
    assert result["result_count"] == 1
    assert result["metadata"]["page"] == 1


def test_empty_results_are_valid():
    result = inspect_response(
        {
            "meta": {"page": 1},
            "results": [],
        }
    )

    assert result["schema_valid"] is True
    assert result["result_count"] == 0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"meta": {}, "results": None},
        {"meta": {}, "results": "invalid"},
        {"meta": {}, "results": [123]},
        {"meta": {}, "results": [{}, None]},
        {"results": []},
        {"meta": None, "results": []},
        {"meta": [], "results": []},
    ],
)
def test_invalid_response_schema(payload):
    result = inspect_response(payload)

    assert result["schema_valid"] is False


def test_non_numeric_found_metadata():
    result = inspect_response(
        {
            "meta": {
                "page": 1,
                "limit": 10,
                "found": ">10",
            },
            "results": [],
        }
    )

    assert result["schema_valid"] is True
    assert result["metadata"]["found"] == ">10"


def test_secret_is_masked():
    settings = Settings(
        _env_file=None,
        openaq_api_key="synthetic-test-secret",
    )

    assert settings.openaq_api_key.get_secret_value() == "synthetic-test-secret"

    assert "synthetic-test-secret" not in repr(settings)
    assert "synthetic-test-secret" not in str(settings)


def test_save_json_utf8(tmp_path):
    path = tmp_path / "nested" / "response.json"

    payload = {
        "name": "Vijećnica",
        "units": "µg/m³",
    }

    save_json(path, payload)

    with path.open(encoding="utf-8") as file:
        restored = json.load(file)

    assert restored == payload


def test_successful_http_request(valid_payload):
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/v3/countries"
        assert request.url.params["limit"] == "10"
        assert request.headers["X-API-Key"] == "test-secret"

        return httpx.Response(
            200,
            json=valid_payload,
            headers={
                "x-ratelimit-limit": "60",
                "x-ratelimit-remaining": "59",
                "x-ratelimit-used": "1",
                "x-ratelimit-reset": "60",
            },
        )

    transport = httpx.MockTransport(handler)

    with httpx.Client(
        transport=transport,
        base_url="https://api.openaq.org/v3",
        headers={"X-API-Key": "test-secret"},
    ) as client:
        report = probe_endpoint(
            client=client,
            name="countries",
            endpoint="/countries",
            params={"limit": 10},
            run_id=RUN_ID,
        )

    assert report["status"] == "success"
    assert report["http_status"] == 200
    assert report["inspection"]["schema_valid"] is True
    assert report["inspection"]["result_count"] == 1
    assert report["response_time_ms"] >= 0
    assert report["response_size_bytes"] > 0

    assert report["rate_limit_headers"]["x-ratelimit-limit"] == "60"

    raw_path = probe.PROJECT_ROOT / report["raw_file"]

    assert raw_path.exists()

    with raw_path.open(encoding="utf-8") as file:
        assert json.load(file) == valid_payload

    assert "test-secret" not in json.dumps(report)


@pytest.mark.parametrize(
    ("status_code", "expected_category"),
    [
        (400, "http_error"),
        (401, "authentication_failed"),
        (403, "access_forbidden"),
        (404, "resource_not_found"),
        (429, "rate_limit_exceeded"),
        (500, "server_error"),
        (503, "server_error"),
    ],
)
def test_http_error_handling(
    status_code,
    expected_category,
):
    def handler(request):
        return httpx.Response(
            status_code,
            json={"message": "Synthetic error"},
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openaq.org/v3",
    ) as client:
        report = probe_endpoint(
            client,
            "countries",
            "/countries",
            {},
            RUN_ID,
        )

    assert report["status"] == "failed"
    assert report["http_status"] == status_code
    assert report["error_category"] == expected_category
    assert "raw_file" not in report


def test_retry_after_header():
    def handler(request):
        return httpx.Response(
            429,
            headers={"Retry-After": "60"},
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openaq.org/v3",
    ) as client:
        report = probe_endpoint(
            client,
            "locations",
            "/locations",
            {},
            RUN_ID,
        )

    assert report["status"] == "failed"
    assert report["rate_limit_headers"]["retry-after"] == "60"


@pytest.mark.parametrize(
    "exception_type",
    [
        httpx.ConnectError,
        httpx.ReadTimeout,
        httpx.ConnectTimeout,
    ],
)
def test_network_error_handling(exception_type):
    def handler(request):
        raise exception_type(
            "Synthetic network error",
            request=request,
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openaq.org/v3",
    ) as client:
        report = probe_endpoint(
            client,
            "countries",
            "/countries",
            {},
            RUN_ID,
        )

    assert report["status"] == "failed"
    assert report["error_category"] == "network_error"
    assert report["error"] == exception_type.__name__


def test_invalid_json_response():
    def handler(request):
        return httpx.Response(
            200,
            content=b"not valid json",
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openaq.org/v3",
    ) as client:
        report = probe_endpoint(
            client,
            "countries",
            "/countries",
            {},
            RUN_ID,
        )

    assert report["status"] == "failed"
    assert report["error_category"] == "processing_error"


def test_non_object_json_response():
    def handler(request):
        return httpx.Response(
            200,
            json=[1, 2, 3],
        )

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openaq.org/v3",
    ) as client:
        report = probe_endpoint(
            client,
            "countries",
            "/countries",
            {},
            RUN_ID,
        )

    assert report["status"] == "failed"
    assert report["error_category"] == "processing_error"


def test_schema_warning_preserves_raw_response():
    payload = {
        "meta": {},
        "results": None,
    }

    def handler(request):
        return httpx.Response(200, json=payload)

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openaq.org/v3",
    ) as client:
        report = probe_endpoint(
            client,
            "countries",
            "/countries",
            {},
            RUN_ID,
        )

    assert report["status"] == "quality_warning"
    assert report["inspection"]["schema_valid"] is False

    raw_path = probe.PROJECT_ROOT / report["raw_file"]

    assert raw_path.exists()


def test_successful_summary():
    reports = [{"status": "success"} for _ in range(4)]

    summary = build_summary(reports, RUN_ID)

    assert summary["planned_requests"] == 4
    assert summary["total_requests"] == 4
    assert summary["successful_requests"] == 4
    assert summary["requests_with_warnings"] == 0
    assert summary["failed_requests"] == 0
    assert summary["all_requests_passed"] is True
    assert summary["country_code"] == "BA"
    assert summary["country_id"] == 132


def test_mixed_summary():
    reports = [
        {"status": "success"},
        {"status": "success"},
        {"status": "quality_warning"},
        {"status": "failed"},
    ]

    summary = build_summary(reports, RUN_ID)

    assert summary["successful_requests"] == 2
    assert summary["requests_with_warnings"] == 1
    assert summary["failed_requests"] == 1
    assert summary["all_requests_passed"] is False


def test_incomplete_summary():
    summary = build_summary(
        [{"status": "success"}],
        RUN_ID,
    )

    assert summary["total_requests"] == 1
    assert summary["all_requests_passed"] is False


def test_empty_summary():
    summary = build_summary([], RUN_ID)

    assert summary["total_requests"] == 0
    assert summary["successful_requests"] == 0
    assert summary["all_requests_passed"] is False
