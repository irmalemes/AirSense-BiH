"""Tests for historical discovery report consolidation."""

import json
from copy import deepcopy

import pandas as pd
import pytest
from scripts import consolidate_historical_discovery as consolidation
from scripts.consolidate_historical_discovery import (
    aggregate_metrics,
    build_backfill_estimate,
    build_expected_combinations,
    build_request_rows,
    build_summary,
    calculate_latency,
    load_latest_reports,
    percentage,
    request_key,
    save_outputs,
)

START_DATE = "2024-02-29"
END_DATE = "2024-02-29"

AIR_QUALITY = "open_meteo_air_quality"
WEATHER = "open_meteo_weather_archive"

TEST_PERIODS = ((START_DATE, END_DATE),)


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Isolate tests from actual project data."""
    raw_dir = tmp_path / "data" / "raw" / "historical"
    report_dir = tmp_path / "data" / "reports" / "historical"

    raw_dir.mkdir(parents=True)
    report_dir.mkdir(parents=True)

    monkeypatch.setattr(
        consolidation,
        "PROJECT_ROOT",
        tmp_path,
    )

    monkeypatch.setattr(
        consolidation,
        "RAW_DIR",
        raw_dir,
    )

    monkeypatch.setattr(
        consolidation,
        "REPORT_DIR",
        report_dir,
    )


@pytest.fixture
def city_ids():
    """Return synthetic city identifiers."""
    return ["sarajevo"]


@pytest.fixture
def source_variables():
    """Return synthetic historical source configurations."""
    return {
        AIR_QUALITY: ["pm2_5", "pm10"],
        WEATHER: ["temperature_2m", "precipitation"],
    }


@pytest.fixture
def source_report():
    """Return a valid synthetic historical request report."""
    return {
        "city_id": "sarajevo",
        "city": "Sarajevo",
        "source": AIR_QUALITY,
        "status": "success",
        "start_date": START_DATE,
        "end_date": END_DATE,
        "http_status": 200,
        "response_time_ms": 100.0,
        "request_params": {
            "latitude": 43.8563,
            "longitude": 18.4131,
            "hourly": "pm2_5,pm10",
            "domains": "cams_europe",
            "timezone": "UTC",
        },
        "response_metadata": {
            "latitude": 43.9,
            "longitude": 18.4,
            "timezone": "GMT",
            "utc_offset_seconds": 0,
        },
        "raw_file": "data/raw/historical/synthetic.json",
        "quality": {
            "expected_hours": 24,
            "returned_hours": 24,
            "matched_hours": 24,
            "expected_values": 48,
            "returned_values": 48,
            "valid_numeric_values": 48,
            "temporal_coverage_percentage": 100.0,
            "timestamps_match": True,
            "schema_valid": True,
            "quality_passed": True,
            "missing_values": 0,
            "invalid_numeric_values": 0,
            "range_violations": 0,
            "missing_expected_hours": 0,
            "duplicate_timestamps": 0,
            "invalid_timestamps": 0,
            "unexpected_hours": 0,
        },
    }


@pytest.fixture
def latest_reports(source_report):
    """Return synthetic reports for both historical sources."""
    weather_report = deepcopy(source_report)

    weather_report["source"] = WEATHER
    weather_report["response_time_ms"] = 200.0

    weather_report["request_params"] = {
        "latitude": 43.8563,
        "longitude": 18.4131,
        "hourly": "temperature_2m,precipitation",
        "models": "era5",
        "timezone": "UTC",
    }

    weather_report["response_metadata"] = {
        "latitude": 43.75,
        "longitude": 18.5,
        "timezone": "GMT",
        "utc_offset_seconds": 0,
    }

    return {
        "sarajevo": {
            "run_id": "20261228T090000000000Z",
            "city_id": "sarajevo",
            "city": "Sarajevo",
            "report_file": ("data/reports/historical/synthetic_historical_discovery.json"),
            "reports": [
                source_report,
                weather_report,
            ],
        }
    }


@pytest.fixture
def request_rows(latest_reports):
    """Return flattened synthetic request rows."""
    return build_request_rows(latest_reports)


def create_summary(rows, city_ids, source_variables):
    """Build a summary using the synthetic discovery period."""
    return build_summary(
        rows,
        city_ids,
        source_variables,
        periods=TEST_PERIODS,
    )


def test_empty_report_directory():
    reports = load_latest_reports(consolidation.REPORT_DIR)

    assert reports == {}


def test_latest_report_selection():
    reports = [
        {
            "city_id": "sarajevo",
            "city": "Sarajevo",
            "run_id": "20261227T090000000000Z",
            "reports": [],
        },
        {
            "city_id": "sarajevo",
            "city": "Sarajevo",
            "run_id": "20261228T090000000000Z",
            "reports": [],
        },
        {
            "city_id": "tuzla",
            "city": "Tuzla",
            "run_id": "20261228T100000000000Z",
            "reports": [],
        },
    ]

    for index, report in enumerate(reports):
        path = consolidation.REPORT_DIR / f"{index}_historical_discovery.json"

        path.write_text(
            json.dumps(report),
            encoding="utf-8",
        )

    latest = load_latest_reports(consolidation.REPORT_DIR)

    assert len(latest) == 2

    assert latest["sarajevo"]["run_id"] == ("20261228T090000000000Z")

    assert latest["tuzla"]["run_id"] == ("20261228T100000000000Z")

    assert latest["sarajevo"]["report_file"].endswith("1_historical_discovery.json")


def test_latest_failed_report_is_not_hidden():
    reports = [
        {
            "city_id": "sarajevo",
            "run_id": "20261227T090000000000Z",
            "all_requests_passed": True,
            "reports": [],
        },
        {
            "city_id": "sarajevo",
            "run_id": "20261228T090000000000Z",
            "all_requests_passed": False,
            "reports": [],
        },
    ]

    for index, report in enumerate(reports):
        path = consolidation.REPORT_DIR / f"{index}_historical_discovery.json"

        path.write_text(
            json.dumps(report),
            encoding="utf-8",
        )

    latest = load_latest_reports(consolidation.REPORT_DIR)

    assert latest["sarajevo"]["all_requests_passed"] is False


def test_build_request_rows(request_rows):
    assert len(request_rows) == 2

    row = request_rows[0]

    assert row["city_id"] == "sarajevo"
    assert row["source"] == AIR_QUALITY
    assert row["expected_hours"] == 24
    assert row["returned_hours"] == 24
    assert row["matched_hours"] == 24
    assert row["expected_values"] == 48
    assert row["returned_values"] == 48
    assert row["valid_numeric_values"] == 48
    assert row["validation_performed"] is True


def test_coordinate_provenance(request_rows):
    air_quality = request_rows[0]
    weather = request_rows[1]

    assert air_quality["requested_latitude"] == 43.8563
    assert air_quality["requested_longitude"] == 18.4131

    assert air_quality["returned_latitude"] == 43.9
    assert air_quality["returned_longitude"] == 18.4

    assert weather["returned_latitude"] == 43.75
    assert weather["returned_longitude"] == 18.5


def test_domain_and_model_provenance(request_rows):
    air_quality = request_rows[0]
    weather = request_rows[1]

    assert air_quality["domain"] == "cams_europe"
    assert air_quality["model"] is None

    assert weather["domain"] is None
    assert weather["model"] == "era5"


def test_request_composite_key(request_rows):
    assert request_key(request_rows[0]) == (
        "sarajevo",
        AIR_QUALITY,
        START_DATE,
        END_DATE,
    )


def test_expected_combinations():
    combinations = build_expected_combinations(
        ["sarajevo", "tuzla"],
        (AIR_QUALITY, WEATHER),
        (
            ("2024-01-01", "2024-01-07"),
            ("2024-02-28", "2024-03-01"),
        ),
    )

    assert len(combinations) == 8

    assert (
        "tuzla",
        WEATHER,
        "2024-02-28",
        "2024-03-01",
    ) in combinations


def test_full_discovery_matrix():
    cities = [
        "sarajevo",
        "tuzla",
        "zenica",
        "banja_luka",
        "mostar",
        "vitez",
        "travnik",
        "bihac",
        "visoko",
        "kakanj",
    ]

    combinations = build_expected_combinations(
        cities,
        consolidation.HISTORICAL_SOURCES,
        consolidation.DISCOVERY_PERIODS,
    )

    assert len(combinations) == 80


def test_complete_coverage(
    request_rows,
    city_ids,
    source_variables,
):
    summary = create_summary(
        request_rows,
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is True
    assert summary["complete_cities"] == 1
    assert summary["expected_combinations"] == 2
    assert summary["actual_combinations"] == 2
    assert summary["successful_combinations"] == 2
    assert summary["success_rate_percentage"] == 100.0

    assert summary["missing_combinations"] == []
    assert summary["unexpected_combinations"] == []
    assert summary["duplicate_combinations"] == []


def test_missing_combination(
    request_rows,
    city_ids,
    source_variables,
):
    summary = create_summary(
        request_rows[:1],
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert summary["complete_cities"] == 0
    assert summary["successful_combinations"] == 1
    assert summary["success_rate_percentage"] == 50.0

    assert summary["missing_combinations"] == [
        (
            "sarajevo",
            WEATHER,
            START_DATE,
            END_DATE,
        )
    ]


def test_duplicate_combination(
    request_rows,
    city_ids,
    source_variables,
):
    rows = request_rows + [deepcopy(request_rows[0])]

    summary = create_summary(
        rows,
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert summary["actual_combinations"] == 2
    assert summary["successful_combinations"] == 2

    assert len(summary["duplicate_combinations"]) == 1

    assert summary["overall_metrics"]["total_requests"] == 3


def test_duplicate_cannot_replace_missing_combination(
    request_rows,
    city_ids,
    source_variables,
):
    rows = [
        request_rows[0],
        deepcopy(request_rows[0]),
    ]

    summary = create_summary(
        rows,
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert summary["overall_metrics"]["total_requests"] == 2
    assert summary["successful_combinations"] == 1

    assert len(summary["missing_combinations"]) == 1
    assert len(summary["duplicate_combinations"]) == 1


def test_unexpected_city(
    request_rows,
    city_ids,
    source_variables,
):
    unexpected = deepcopy(request_rows[0])
    unexpected["city_id"] = "unknown_city"

    summary = create_summary(
        request_rows + [unexpected],
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert len(summary["unexpected_combinations"]) == 1


def test_unexpected_period(
    request_rows,
    city_ids,
    source_variables,
):
    unexpected = deepcopy(request_rows[0])

    unexpected["start_date"] = "2024-03-01"
    unexpected["end_date"] = "2024-03-01"

    summary = create_summary(
        request_rows + [unexpected],
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert len(summary["unexpected_combinations"]) == 1


@pytest.mark.parametrize(
    "status",
    ["failed", "quality_warning"],
)
def test_unsuccessful_request(
    request_rows,
    city_ids,
    source_variables,
    status,
):
    request_rows[0]["status"] = status

    summary = create_summary(
        request_rows,
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert summary["successful_combinations"] == 1


def test_success_status_without_quality_pass(
    request_rows,
    city_ids,
    source_variables,
):
    request_rows[0]["quality_passed"] = False

    summary = create_summary(
        request_rows,
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert summary["successful_combinations"] == 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("returned_hours", 23),
        ("matched_hours", 23),
        ("returned_values", 47),
        ("valid_numeric_values", 47),
        ("validation_performed", False),
    ],
)
def test_inconsistent_coverage_metrics(
    request_rows,
    city_ids,
    source_variables,
    field,
    value,
):
    request_rows[0][field] = value

    summary = create_summary(
        request_rows,
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False


def test_aggregate_metrics(request_rows):
    metrics = aggregate_metrics(request_rows)

    assert metrics["total_requests"] == 2
    assert metrics["successful_requests"] == 2

    assert metrics["expected_hourly_records"] == 48
    assert metrics["returned_hourly_records"] == 48
    assert metrics["matched_hourly_records"] == 48

    assert metrics["expected_values"] == 96
    assert metrics["returned_values"] == 96
    assert metrics["valid_numeric_values"] == 96

    assert metrics["temporal_coverage_percentage"] == 100.0
    assert metrics["numeric_completeness_percentage"] == 100.0

    assert metrics["exact_timestamp_matches"] == 2
    assert metrics["valid_schemas"] == 2
    assert metrics["quality_passed_requests"] == 2
    assert metrics["unchecked_requests"] == 0


def test_quality_metric_aggregation(request_rows):
    request_rows[0]["missing_values"] = 2
    request_rows[0]["invalid_numeric_values"] = 1
    request_rows[1]["range_violations"] = 3

    metrics = aggregate_metrics(request_rows)
    quality = metrics["quality_metrics"]

    assert quality["missing_values"] == 2
    assert quality["invalid_numeric_values"] == 1
    assert quality["range_violations"] == 3


def test_unchecked_quality_metrics(request_rows):
    request_rows[0]["missing_values"] = None
    request_rows[0]["validation_performed"] = False

    metrics = aggregate_metrics(request_rows)

    assert metrics["unchecked_requests"] == 1

    assert metrics["quality_metrics"]["missing_values"] == 0

    assert metrics["quality_metrics"]["missing_values_unchecked"] == 1


def test_failed_report_without_quality(latest_reports):
    report = latest_reports["sarajevo"]["reports"][0]

    report["status"] = "failed"
    report["http_status"] = 503

    del report["quality"]
    del report["response_metadata"]

    rows = build_request_rows(latest_reports)
    failed = rows[0]

    assert failed["status"] == "failed"
    assert failed["http_status"] == 503
    assert failed["expected_hours"] == 24
    assert failed["returned_hours"] == 0
    assert failed["expected_values"] == 48
    assert failed["returned_values"] == 0

    assert failed["validation_performed"] is False
    assert failed["quality_passed"] is None
    assert failed["missing_values"] is None
    assert failed["returned_latitude"] is None


def test_empty_aggregation():
    metrics = aggregate_metrics([])

    assert metrics["total_requests"] == 0
    assert metrics["expected_values"] == 0
    assert metrics["returned_values"] == 0

    assert metrics["temporal_coverage_percentage"] is None
    assert metrics["numeric_completeness_percentage"] is None


def test_empty_coverage(
    city_ids,
    source_variables,
):
    summary = create_summary(
        [],
        city_ids,
        source_variables,
    )

    assert summary["coverage_complete"] is False
    assert summary["discovered_cities"] == 0
    assert summary["complete_cities"] == 0
    assert summary["successful_combinations"] == 0
    assert len(summary["missing_combinations"]) == 2


def test_latency_statistics():
    rows = [
        {"response_time_ms": 100.0},
        {"response_time_ms": 200.0},
        {"response_time_ms": 300.0},
        {"response_time_ms": None},
    ]

    latency = calculate_latency(rows)

    assert latency == {
        "sample_count": 3,
        "min_ms": 100.0,
        "mean_ms": 200.0,
        "median_ms": 200.0,
        "max_ms": 300.0,
    }


def test_empty_latency_statistics():
    latency = calculate_latency([{"response_time_ms": None}])

    assert latency["sample_count"] == 0
    assert latency["min_ms"] is None
    assert latency["mean_ms"] is None
    assert latency["median_ms"] is None
    assert latency["max_ms"] is None


@pytest.mark.parametrize(
    ("numerator", "denominator", "expected"),
    [
        (1, 2, 50.0),
        (2, 2, 100.0),
        (0, 10, 0.0),
        (1, 3, 33.3333),
        (0, 0, None),
    ],
)
def test_percentage(
    numerator,
    denominator,
    expected,
):
    assert (
        percentage(
            numerator,
            denominator,
        )
        == expected
    )


def test_backfill_estimate():
    source_variables = {
        AIR_QUALITY: [
            "pm2_5",
            "pm10",
            "nitrogen_dioxide",
            "sulphur_dioxide",
            "carbon_monoxide",
            "ozone",
        ],
        WEATHER: [
            "temperature_2m",
            "relative_humidity_2m",
            "wind_speed_10m",
            "wind_direction_10m",
            "precipitation",
            "surface_pressure",
        ],
    }

    estimate = build_backfill_estimate(
        10,
        source_variables,
    )

    assert estimate["hours_per_city"] == 17544
    assert estimate["potential_city_hour_rows"] == 175440

    assert estimate["potential_source_hourly_records"] == 350880

    assert estimate["potential_numeric_values"] == 2105280
    assert estimate["availability_verified"] is False


def test_grouped_metrics(
    request_rows,
    city_ids,
    source_variables,
):
    summary = create_summary(
        request_rows,
        city_ids,
        source_variables,
    )

    city = summary["city_metrics"]["sarajevo"]

    air_quality = summary["source_metrics"][AIR_QUALITY]
    weather = summary["source_metrics"][WEATHER]

    period = summary["period_metrics"][f"{START_DATE}_{END_DATE}"]

    assert city["total_requests"] == 2
    assert city["valid_numeric_values"] == 96

    assert air_quality["total_requests"] == 1
    assert air_quality["valid_numeric_values"] == 48

    assert weather["total_requests"] == 1
    assert weather["valid_numeric_values"] == 48

    assert period["total_requests"] == 2
    assert period["valid_numeric_values"] == 96


def test_local_storage_counts(
    request_rows,
    city_ids,
    source_variables,
):
    raw_file = consolidation.RAW_DIR / "synthetic.json"

    raw_file.write_text(
        "{}",
        encoding="utf-8",
    )

    report_file = consolidation.REPORT_DIR / "synthetic_historical_discovery.json"

    report_file.write_text(
        "{}",
        encoding="utf-8",
    )

    summary = create_summary(
        request_rows,
        city_ids,
        source_variables,
    )

    assert summary["local_storage"] == {
        "historical_raw_files": 1,
        "historical_reports": 1,
    }


def test_save_outputs(
    request_rows,
    city_ids,
    source_variables,
):
    summary = create_summary(
        request_rows,
        city_ids,
        source_variables,
    )

    save_outputs(summary, request_rows)

    json_path = consolidation.REPORT_DIR / "consolidated_historical_summary.json"

    csv_path = consolidation.REPORT_DIR / "consolidated_historical_requests.csv"

    assert json_path.is_file()
    assert csv_path.is_file()

    with json_path.open(encoding="utf-8") as file:
        saved_summary = json.load(file)

    assert saved_summary["coverage_complete"] is True
    assert saved_summary["successful_combinations"] == 2

    frame = pd.read_csv(csv_path)

    assert len(frame) == 2

    assert frame["valid_numeric_values"].sum() == 96

    assert (
        frame.duplicated(
            subset=[
                "city_id",
                "source",
                "start_date",
                "end_date",
            ]
        ).sum()
        == 0
    )
