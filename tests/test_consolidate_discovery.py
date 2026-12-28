"""Unit and regression tests for discovery report consolidation."""

import json
from copy import deepcopy

import pytest
from scripts import consolidate_discovery as consolidation


@pytest.fixture
def city_configs():
    """Provide synthetic city configuration."""
    return {
        "Sarajevo": {
            "id": "sarajevo",
            "name": "Sarajevo",
            "latitude": 43.8563,
            "longitude": 18.4131,
        }
    }


@pytest.fixture
def source_report():
    """Provide a synthetic successful source report."""
    return {
        "source": "open_meteo_air_quality",
        "data_type": "modelled",
        "status": "success",
        "http_status": 200,
        "response_time_ms": 200.0,
        "response_size_bytes": 1024,
        "response_metadata": {
            "latitude": 43.9,
            "longitude": 18.4,
            "timezone": "GMT",
            "utc_offset_seconds": 0,
        },
        "inspection": {
            "row_count": 4,
            "first_timestamp": "2025-01-01T00:00",
            "last_timestamp": "2025-01-01T03:00",
            "missing_hours": 0,
            "duplicate_timestamps": 0,
            "invalid_timestamps": 0,
            "irregular_intervals": 0,
            "schema_valid": True,
            "chronological_order": True,
            "variables": {
                "pm2_5": {
                    "available": True,
                    "unit": "μg/m³",
                    "value_count": 4,
                    "missing_count": 0,
                    "invalid_numeric_count": 0,
                },
                "pm10": {
                    "available": True,
                    "unit": "μg/m³",
                    "value_count": 4,
                    "missing_count": 0,
                    "invalid_numeric_count": 0,
                },
            },
        },
        "raw_file": "data/raw/synthetic_response.json",
    }


@pytest.fixture
def latest_reports(source_report):
    """Provide synthetic discovery reports grouped by city."""
    return {
        "Sarajevo": {
            "city": "Sarajevo",
            "run_id": "20250101T120000000000Z",
            "report_file": "data/reports/synthetic_discovery.json",
            "reports": [source_report],
        }
    }


@pytest.fixture
def source_rows(latest_reports, city_configs):
    """Provide flattened source records."""
    return consolidation.build_source_rows(
        latest_reports,
        city_configs,
    )


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Prevent tests from depending on local discovery artifacts."""
    raw_dir = tmp_path / "raw"
    report_dir = tmp_path / "reports"

    raw_dir.mkdir()
    report_dir.mkdir()

    monkeypatch.setattr(consolidation, "RAW_DIR", raw_dir)
    monkeypatch.setattr(consolidation, "REPORT_DIR", report_dir)


def test_latest_report_selection(tmp_path, monkeypatch):
    """Only the latest report for each city should be selected."""
    monkeypatch.setattr(consolidation, "PROJECT_ROOT", tmp_path)

    reports = [
        {
            "city": "Sarajevo",
            "run_id": "20250101T120000000000Z",
            "reports": [],
        },
        {
            "city": "Sarajevo",
            "run_id": "20250102T120000000000Z",
            "reports": [],
        },
        {
            "city": "Tuzla",
            "run_id": "20250101T120000000000Z",
            "reports": [],
        },
    ]

    for index, report in enumerate(reports):
        path = tmp_path / f"{index}_discovery.json"

        path.write_text(
            json.dumps(report),
            encoding="utf-8",
        )

    result = consolidation.load_latest_reports(tmp_path)

    assert len(result) == 2
    assert result["Sarajevo"]["run_id"] == "20250102T120000000000Z"
    assert result["Tuzla"]["run_id"] == "20250101T120000000000Z"


def test_empty_report_directory(tmp_path):
    """An empty directory should return no discovery reports."""
    assert consolidation.load_latest_reports(tmp_path) == {}


def test_value_count_regression(source_rows):
    """Use value_count rather than a nonexistent count field."""
    assert len(source_rows) == 1

    row = source_rows[0]

    assert row["hourly_records"] == 4
    assert row["available_variables"] == 2
    assert row["value_count"] == 8
    assert row["valid_numeric_values"] == 8


def test_missing_and_invalid_values(latest_reports, city_configs):
    """Missing and invalid values should reduce valid value counts."""
    report = latest_reports["Sarajevo"]["reports"][0]

    variables = report["inspection"]["variables"]

    variables["pm2_5"]["missing_count"] = 1
    variables["pm10"]["invalid_numeric_count"] = 1

    rows = consolidation.build_source_rows(
        latest_reports,
        city_configs,
    )

    assert rows[0]["value_count"] == 8
    assert rows[0]["missing_values"] == 1
    assert rows[0]["invalid_values"] == 1
    assert rows[0]["valid_numeric_values"] == 6


def test_missing_required_value_count(latest_reports, city_configs):
    """Missing required fields should raise an explicit error."""
    report = latest_reports["Sarajevo"]["reports"][0]

    del report["inspection"]["variables"]["pm2_5"]["value_count"]

    with pytest.raises(KeyError, match="value_count"):
        consolidation.build_source_rows(
            latest_reports,
            city_configs,
        )


def test_unavailable_variable(latest_reports, city_configs):
    """Unavailable variables should not contribute to value totals."""
    report = latest_reports["Sarajevo"]["reports"][0]

    report["inspection"]["variables"]["pm10"] = {
        "available": False,
    }

    rows = consolidation.build_source_rows(
        latest_reports,
        city_configs,
    )

    assert rows[0]["available_variables"] == 1
    assert rows[0]["value_count"] == 4


def test_coordinate_provenance(source_rows):
    """Requested and returned coordinates must remain separate."""
    row = source_rows[0]

    assert row["requested_latitude"] == 43.8563
    assert row["requested_longitude"] == 18.4131
    assert row["returned_latitude"] == 43.9
    assert row["returned_longitude"] == 18.4


def test_complete_coverage(source_rows, city_configs):
    """All expected successful combinations imply complete coverage."""
    summary = consolidation.build_summary(
        source_rows,
        city_configs,
        ["open_meteo_air_quality"],
    )

    assert summary["coverage_complete"] is True
    assert summary["complete_cities"] == 1
    assert summary["successful_combinations"] == 1
    assert summary["success_rate_percentage"] == 100.0
    assert summary["total_hourly_records"] == 4
    assert summary["total_value_count"] == 8
    assert summary["total_valid_numeric_values"] == 8


def test_missing_source_combination(source_rows, city_configs):
    """Missing expected sources must produce incomplete coverage."""
    summary = consolidation.build_summary(
        source_rows,
        city_configs,
        [
            "open_meteo_air_quality",
            "open_meteo_weather_archive",
        ],
    )

    assert summary["coverage_complete"] is False
    assert summary["expected_combinations"] == 2
    assert summary["successful_combinations"] == 1
    assert summary["success_rate_percentage"] == 50.0
    assert summary["complete_cities"] == 0

    assert (
        "Sarajevo",
        "open_meteo_weather_archive",
    ) in summary["missing_combinations"]


def test_duplicate_source_combination(source_rows, city_configs):
    """Duplicate city-source combinations must be detected."""
    rows = source_rows + deepcopy(source_rows)

    summary = consolidation.build_summary(
        rows,
        city_configs,
        ["open_meteo_air_quality"],
    )

    assert summary["coverage_complete"] is False
    assert summary["actual_combinations"] == 1

    assert (
        "Sarajevo",
        "open_meteo_air_quality",
    ) in summary["duplicate_combinations"]


def test_unexpected_source_combination(source_rows, city_configs):
    """Unexpected sources must be reported."""
    unexpected_row = deepcopy(source_rows[0])
    unexpected_row["source"] = "unexpected_source"

    rows = source_rows + [unexpected_row]

    summary = consolidation.build_summary(
        rows,
        city_configs,
        ["open_meteo_air_quality"],
    )

    assert summary["coverage_complete"] is False

    assert (
        "Sarajevo",
        "unexpected_source",
    ) in summary["unexpected_combinations"]


@pytest.mark.parametrize(
    "status",
    ["failed", "quality_warning"],
)
def test_unsuccessful_source_status(source_rows, city_configs, status):
    """Failed requests and warnings must prevent complete coverage."""
    source_rows[0]["status"] = status

    summary = consolidation.build_summary(
        source_rows,
        city_configs,
        ["open_meteo_air_quality"],
    )

    assert summary["coverage_complete"] is False
    assert summary["successful_combinations"] == 0
    assert summary["success_rate_percentage"] == 0.0
    assert summary["status_counts"][status] == 1


def test_unchecked_timestamp_metrics(source_rows, city_configs):
    """Unchecked metrics must remain distinguishable from zero errors."""
    source_rows[0]["missing_hours"] = None

    summary = consolidation.build_summary(
        source_rows,
        city_configs,
        ["open_meteo_air_quality"],
    )

    quality = summary["quality_metrics"]

    assert quality["missing_hours"] == 0
    assert quality["missing_hours_unchecked"] == 1


def test_latency_statistics():
    """Calculate latency statistics from available measurements."""
    rows = [
        {"response_time_ms": 100.0},
        {"response_time_ms": 200.0},
        {"response_time_ms": 300.0},
        {"response_time_ms": None},
    ]

    result = consolidation.calculate_latency(rows)

    assert result["sample_count"] == 3
    assert result["min_ms"] == 100.0
    assert result["mean_ms"] == 200.0
    assert result["median_ms"] == 200.0
    assert result["max_ms"] == 300.0


def test_empty_latency_statistics():
    """No latency samples should produce undefined statistics."""
    result = consolidation.calculate_latency([])

    assert result["sample_count"] == 0
    assert result["min_ms"] is None
    assert result["mean_ms"] is None
    assert result["median_ms"] is None
    assert result["max_ms"] is None


def test_failed_report_without_inspection(latest_reports, city_configs):
    """Failed requests may not contain inspection metadata."""
    report = latest_reports["Sarajevo"]["reports"][0]

    report["status"] = "failed"
    report["http_status"] = 503

    del report["inspection"]
    del report["response_metadata"]

    rows = consolidation.build_source_rows(
        latest_reports,
        city_configs,
    )

    assert rows[0]["status"] == "failed"
    assert rows[0]["hourly_records"] == 0
    assert rows[0]["value_count"] == 0
    assert rows[0]["schema_valid"] is None
    assert rows[0]["missing_hours"] is None
