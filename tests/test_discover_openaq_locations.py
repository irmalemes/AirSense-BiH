"""Unit tests for OpenAQ station discovery and metadata normalization."""

import json
from copy import deepcopy

import httpx
import pandas as pd
import pytest
from scripts import discover_openaq_locations as discovery
from scripts import probe_openaq as probe
from scripts.discover_openaq_locations import (
    as_mapping,
    build_summary,
    discover_locations,
    extract_datetime,
    extract_location_rows,
    extract_sensor_rows,
    save_outputs,
    valid_coordinates,
)

RUN_ID = "20260101T000000000000Z"


@pytest.fixture(autouse=True)
def isolated_storage(tmp_path, monkeypatch):
    """Keep synthetic test data separate from real discovery data."""
    monkeypatch.setattr(probe, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(probe, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(discovery, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(discovery, "REPORT_DIR", tmp_path / "reports")


@pytest.fixture
def sample_location():
    """Return a synthetic monitoring location."""
    return {
        "id": 1001,
        "name": "Synthetic Sarajevo Station",
        "locality": "Sarajevo",
        "country": {
            "id": 132,
            "code": "BA",
            "name": "Bosnia and Herzegovina",
        },
        "coordinates": {
            "latitude": 43.85,
            "longitude": 18.41,
        },
        "timezone": "Europe/Sarajevo",
        "isMobile": False,
        "isMonitor": True,
        "provider": {
            "id": 10,
            "name": "Synthetic Provider",
        },
        "owner": {
            "id": 20,
            "name": "Synthetic Owner",
        },
        "datetimeFirst": {
            "utc": "2024-01-01T00:00:00Z",
        },
        "datetimeLast": {
            "utc": "2025-12-31T23:00:00Z",
        },
        "sensors": [
            {
                "id": 2001,
                "name": "PM2.5 Sensor",
                "parameter": {
                    "id": 2,
                    "name": "pm25",
                    "displayName": "PM2.5",
                    "units": "µg/m³",
                },
            },
            {
                "id": 2002,
                "name": "PM10 Sensor",
                "parameter": {
                    "id": 1,
                    "name": "pm10",
                    "displayName": "PM10",
                    "units": "µg/m³",
                },
            },
        ],
    }


@pytest.fixture
def sample_locations(sample_location):
    """Return two locations with distinct identifiers."""
    second = deepcopy(sample_location)

    second["id"] = 1002
    second["name"] = "Synthetic Banja Luka Station"
    second["locality"] = "Banja Luka"
    second["coordinates"] = {
        "latitude": 44.77,
        "longitude": 17.19,
    }

    second["sensors"][0]["id"] = 2003
    second["sensors"][1]["id"] = 2004

    return [sample_location, second]


@pytest.fixture
def pagination_metadata():
    """Return successful pagination metadata."""
    return {
        "pagination_complete": True,
        "stop_reason": "last_partial_page",
        "page_size": 100,
        "pages_requested": 1,
        "successful_pages": 1,
        "unique_locations": 2,
        "duplicate_location_ids": [],
        "duplicate_location_count": 0,
    }


def make_location(location_id):
    """Create a minimal synthetic location."""
    return {"id": location_id}


def make_payload(page, limit, results, found="unknown"):
    """Create a synthetic paginated API response."""
    return {
        "meta": {
            "page": page,
            "limit": limit,
            "found": found,
        },
        "results": results,
    }


def run_discovery(pages, page_size=2, max_pages=10):
    """Execute discovery using mocked HTTP responses."""
    requested_pages = []

    def handler(request):
        assert request.url.path == "/v3/locations"
        assert request.url.params["countries_id"] == "132"
        assert request.url.params["limit"] == str(page_size)

        page = int(request.url.params["page"])
        requested_pages.append(page)

        response = pages[page]

        if isinstance(response, int):
            return httpx.Response(response)

        return httpx.Response(200, json=response)

    with httpx.Client(
        transport=httpx.MockTransport(handler),
        base_url="https://api.openaq.org/v3",
    ) as client:
        locations, reports, pagination = discover_locations(
            client=client,
            run_id=RUN_ID,
            page_size=page_size,
            max_pages=max_pages,
            request_interval=0,
        )

    return locations, reports, pagination, requested_pages


def test_single_partial_page():
    pages = {
        1: make_payload(1, 2, [make_location(1)]),
    }

    locations, reports, pagination, requested = run_discovery(pages)

    assert len(locations) == 1
    assert len(reports) == 1
    assert requested == [1]
    assert pagination["pagination_complete"] is True
    assert pagination["stop_reason"] == "last_partial_page"


def test_multiple_pages():
    pages = {
        1: make_payload(
            1,
            2,
            [make_location(1), make_location(2)],
            found=">2",
        ),
        2: make_payload(
            2,
            2,
            [make_location(3)],
            found=3,
        ),
    }

    locations, reports, pagination, requested = run_discovery(pages)

    assert [item["id"] for item in locations] == [1, 2, 3]
    assert len(reports) == 2
    assert requested == [1, 2]
    assert pagination["pagination_complete"] is True
    assert pagination["unique_locations"] == 3
    assert pagination["successful_pages"] == 2


def test_exact_page_boundary():
    pages = {
        1: make_payload(1, 2, [make_location(1), make_location(2)]),
        2: make_payload(2, 2, []),
    }

    locations, _, pagination, requested = run_discovery(pages)

    assert len(locations) == 2
    assert requested == [1, 2]
    assert pagination["pagination_complete"] is True
    assert pagination["stop_reason"] == "empty_page"


def test_empty_inventory():
    pages = {1: make_payload(1, 2, [], found=0)}

    locations, _, pagination, requested = run_discovery(pages)

    assert locations == []
    assert requested == [1]
    assert pagination["pagination_complete"] is True
    assert pagination["unique_locations"] == 0


def test_repeated_page():
    pages = {
        1: make_payload(1, 2, [make_location(1), make_location(2)]),
        2: make_payload(2, 2, [make_location(2), make_location(1)]),
    }

    locations, _, pagination, requested = run_discovery(pages)

    assert len(locations) == 2
    assert requested == [1, 2]
    assert pagination["pagination_complete"] is False
    assert pagination["stop_reason"] == "repeated_page"
    assert pagination["duplicate_location_ids"] == [1, 2]


def test_duplicate_locations_across_pages():
    pages = {
        1: make_payload(1, 2, [make_location(1), make_location(2)]),
        2: make_payload(2, 2, [make_location(2)]),
    }

    locations, _, pagination, _ = run_discovery(pages)

    assert len(locations) == 2
    assert pagination["duplicate_location_count"] == 1
    assert pagination["duplicate_location_ids"] == [2]


def test_duplicate_locations_within_page():
    pages = {
        1: make_payload(1, 2, [make_location(1), make_location(1)]),
        2: make_payload(2, 2, []),
    }

    locations, _, pagination, _ = run_discovery(pages)

    assert len(locations) == 1
    assert pagination["duplicate_location_ids"] == [1]


@pytest.mark.parametrize(
    "location_id",
    [None, 0, -1, "1001", True, 1.5],
)
def test_invalid_location_identifier(location_id):
    pages = {
        1: make_payload(1, 2, [make_location(location_id)]),
    }

    locations, _, pagination, _ = run_discovery(pages)

    assert locations == []
    assert pagination["pagination_complete"] is False
    assert pagination["stop_reason"] == "invalid_location_identifier"


def test_missing_location_identifier():
    pages = {1: make_payload(1, 2, [{}])}

    locations, _, pagination, _ = run_discovery(pages)

    assert locations == []
    assert pagination["pagination_complete"] is False
    assert pagination["stop_reason"] == "invalid_location_identifier"


def test_unexpected_page_number():
    pages = {
        1: make_payload(2, 2, [make_location(1)]),
    }

    _, _, pagination, _ = run_discovery(pages)

    assert pagination["pagination_complete"] is False
    assert pagination["stop_reason"] == "unexpected_page_number"


def test_unexpected_page_limit():
    pages = {
        1: make_payload(1, 50, [make_location(1)]),
    }

    _, _, pagination, _ = run_discovery(pages)

    assert pagination["pagination_complete"] is False
    assert pagination["stop_reason"] == "unexpected_page_limit"


def test_unexpected_page_size():
    pages = {
        1: make_payload(
            1,
            2,
            [make_location(1), make_location(2), make_location(3)],
        ),
    }

    _, _, pagination, _ = run_discovery(pages)

    assert pagination["pagination_complete"] is False
    assert pagination["stop_reason"] == "unexpected_page_size"


def test_maximum_pages_reached():
    pages = {
        1: make_payload(1, 2, [make_location(1), make_location(2)]),
    }

    locations, _, pagination, requested = run_discovery(pages, max_pages=1)

    assert len(locations) == 2
    assert requested == [1]
    assert pagination["pagination_complete"] is False
    assert pagination["stop_reason"] == "maximum_pages_reached"


@pytest.mark.parametrize("status_code", [401, 403, 429, 503])
def test_pagination_http_failure(status_code):
    pages = {
        1: make_payload(1, 2, [make_location(1), make_location(2)]),
        2: status_code,
    }

    locations, reports, pagination, requested = run_discovery(pages)

    assert len(locations) == 2
    assert len(reports) == 2
    assert requested == [1, 2]
    assert reports[-1]["http_status"] == status_code
    assert pagination["pagination_complete"] is False
    assert pagination["successful_pages"] == 1
    assert pagination["stop_reason"] == "request_failed_or_invalid"


def test_invalid_page_schema():
    pages = {
        1: {"meta": {}, "results": None},
    }

    _, reports, pagination, _ = run_discovery(pages)

    assert reports[0]["status"] == "quality_warning"
    assert pagination["pagination_complete"] is False


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"page_size": 0}, "Invalid page size"),
        ({"page_size": 1001}, "Invalid page size"),
        ({"max_pages": 0}, "Maximum pages must be positive"),
        (
            {"request_interval": -1},
            "Request interval cannot be negative",
        ),
    ],
)
def test_invalid_pagination_configuration(kwargs, message):
    def handler(request):
        pytest.fail("Invalid configuration must not send requests.")

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(ValueError, match=message),
    ):
        discover_locations(client, RUN_ID, **kwargs)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ({"id": 1}, {"id": 1}),
        ({}, {}),
        (None, {}),
        ([], {}),
        ("invalid", {}),
        (123, {}),
    ],
)
def test_as_mapping(value, expected):
    assert as_mapping(value) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (
            "2024-01-01T00:00:00Z",
            "2024-01-01T00:00:00Z",
        ),
        (
            {"utc": "2024-01-01T00:00:00Z"},
            "2024-01-01T00:00:00Z",
        ),
        ({"local": "2024-01-01T01:00:00+01:00"}, None),
        (None, None),
        (123, None),
    ],
)
def test_extract_datetime(value, expected):
    assert extract_datetime(value) == expected


def test_location_metadata_extraction(sample_location):
    rows = extract_location_rows([sample_location])

    assert len(rows) == 1

    row = rows[0]

    assert row["location_id"] == 1001
    assert row["location_name"] == "Synthetic Sarajevo Station"
    assert row["country_id"] == 132
    assert row["country_code"] == "BA"
    assert row["latitude"] == 43.85
    assert row["longitude"] == 18.41
    assert row["timezone"] == "Europe/Sarajevo"
    assert row["is_mobile"] is False
    assert row["is_monitor"] is True
    assert row["provider_id"] == 10
    assert row["provider_name"] == "Synthetic Provider"
    assert row["owner_id"] == 20
    assert row["owner_name"] == "Synthetic Owner"
    assert row["datetime_first_utc"] == "2024-01-01T00:00:00Z"
    assert row["datetime_last_utc"] == "2025-12-31T23:00:00Z"
    assert row["sensor_metadata_available"] is True
    assert row["sensor_count"] == 2
    assert row["target_parameter_count"] == 2
    assert row["target_parameters"] == ["pm10", "pm25"]


def test_missing_optional_location_metadata():
    row = extract_location_rows([{"id": 1001}])[0]

    assert row["location_id"] == 1001
    assert row["latitude"] is None
    assert row["longitude"] is None
    assert row["provider_name"] is None
    assert row["owner_name"] is None
    assert row["sensor_metadata_available"] is False
    assert row["sensor_count"] == 0
    assert row["target_parameters"] == []


def test_empty_sensor_list(sample_location):
    sample_location["sensors"] = []

    row = extract_location_rows([sample_location])[0]

    assert row["sensor_metadata_available"] is True
    assert row["sensor_count"] == 0
    assert row["target_parameter_count"] == 0


def test_unique_location_parameters(sample_location):
    duplicate = deepcopy(sample_location["sensors"][0])
    duplicate["id"] = 2005

    sample_location["sensors"].append(duplicate)

    row = extract_location_rows([sample_location])[0]

    assert row["sensor_count"] == 3
    assert row["target_parameter_count"] == 2


def test_non_target_parameter(sample_location):
    sample_location["sensors"].append(
        {
            "id": 2005,
            "parameter": {
                "name": "temperature",
                "units": "c",
            },
        }
    )

    row = extract_location_rows([sample_location])[0]

    assert "temperature" in row["parameters"]
    assert "temperature" not in row["target_parameters"]
    assert row["target_parameter_count"] == 2


def test_sensor_metadata_extraction(sample_location):
    rows = extract_sensor_rows([sample_location])

    assert len(rows) == 2

    row = rows[0]

    assert row["location_id"] == 1001
    assert row["sensor_id"] == 2001
    assert row["sensor_name"] == "PM2.5 Sensor"
    assert row["parameter_id"] == 2
    assert row["parameter_name"] == "pm25"
    assert row["parameter_display_name"] == "PM2.5"
    assert row["units"] == "µg/m³"
    assert row["is_target_parameter"] is True


def test_missing_sensor_metadata():
    assert extract_sensor_rows([{"id": 1001}]) == []


def test_invalid_sensor_objects(sample_location):
    sample_location["sensors"].extend([None, 123, "invalid"])

    rows = extract_sensor_rows([sample_location])

    assert len(rows) == 2

    location_row = extract_location_rows([sample_location])[0]

    assert location_row["target_parameter_count"] == 2


def test_missing_parameter_metadata(sample_location):
    sample_location["sensors"] = [{"id": 2001}]

    row = extract_sensor_rows([sample_location])[0]

    assert row["sensor_id"] == 2001
    assert row["parameter_name"] is None
    assert row["units"] is None
    assert row["is_target_parameter"] is False


def test_non_target_sensor(sample_location):
    sample_location["sensors"] = [
        {
            "id": 2001,
            "parameter": {"name": "temperature"},
        }
    ]

    row = extract_sensor_rows([sample_location])[0]

    assert row["is_target_parameter"] is False


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (43.85, 18.41),
        (0, 0),
        (-90, -180),
        (90, 180),
        (44, 17),
    ],
)
def test_valid_coordinates(latitude, longitude):
    assert valid_coordinates(latitude, longitude) is True


@pytest.mark.parametrize(
    ("latitude", "longitude"),
    [
        (91, 18),
        (-91, 18),
        (44, 181),
        (44, -181),
        (None, 18),
        (44, None),
        ("44", 18),
        (True, 18),
        (44, False),
        (float("nan"), 18),
        (44, float("inf")),
    ],
)
def test_invalid_coordinates(latitude, longitude):
    assert valid_coordinates(latitude, longitude) is False


def test_complete_discovery_summary(
    sample_locations,
    pagination_metadata,
):
    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [{"status": "success"}],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["discovery_complete"] is True
    assert summary["total_locations"] == 2
    assert summary["unique_location_ids"] == 2
    assert summary["stationary_locations"] == 2
    assert summary["mobile_locations"] == 0
    assert summary["unknown_mobility_locations"] == 0
    assert summary["monitor_locations"] == 2
    assert summary["locations_with_valid_coordinates"] == 2
    assert summary["locations_with_invalid_coordinates"] == 0
    assert summary["country_mismatches"] == 0
    assert summary["locations_with_sensor_metadata"] == 2
    assert summary["locations_with_target_parameters"] == 2
    assert summary["locations_with_all_target_parameters"] == 0
    assert summary["total_embedded_sensors"] == 4
    assert summary["unique_sensor_ids"] == 4
    assert summary["invalid_sensor_identifiers"] == 0
    assert summary["duplicate_sensor_ids"] == []
    assert summary["historical_measurements_verified"] is False


def test_provider_and_parameter_aggregation(
    sample_locations,
    pagination_metadata,
):
    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["provider_location_counts"] == {
        "Synthetic Provider": 2,
    }

    assert summary["parameter_sensor_counts"] == {
        "pm10": 2,
        "pm25": 2,
    }

    assert summary["target_parameter_sensor_counts"] == {
        "pm10": 2,
        "pm25": 2,
    }

    counts = summary["target_parameter_location_counts"]

    assert counts["pm25"] == 2
    assert counts["pm10"] == 2
    assert counts["no2"] == 0


def test_incomplete_pagination_summary(
    sample_locations,
    pagination_metadata,
):
    pagination_metadata["pagination_complete"] = False

    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["discovery_complete"] is False


def test_duplicate_pagination_identifiers(
    sample_locations,
    pagination_metadata,
):
    pagination_metadata["duplicate_location_count"] = 1
    pagination_metadata["duplicate_location_ids"] = [1001]

    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["discovery_complete"] is False


def test_country_mismatch(
    sample_locations,
    pagination_metadata,
):
    sample_locations[0]["country"]["code"] = "XX"

    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["country_mismatches"] == 1
    assert summary["discovery_complete"] is False


def test_duplicate_location_rows(
    sample_locations,
    pagination_metadata,
):
    rows = extract_location_rows(sample_locations)
    rows.append(deepcopy(rows[0]))

    summary = build_summary(
        rows,
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["total_locations"] == 3
    assert summary["unique_location_ids"] == 2
    assert summary["discovery_complete"] is False


def test_duplicate_sensor_identifiers(
    sample_locations,
    pagination_metadata,
):
    sample_locations[1]["sensors"][0]["id"] = 2001

    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["total_embedded_sensors"] == 4
    assert summary["unique_sensor_ids"] == 3
    assert summary["duplicate_sensor_ids"] == [2001]


def test_invalid_sensor_identifiers(
    sample_locations,
    pagination_metadata,
):
    sample_locations[0]["sensors"][0]["id"] = None
    sample_locations[0]["sensors"][1]["id"] = True

    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["invalid_sensor_identifiers"] == 2
    assert summary["unique_sensor_ids"] == 2


def test_invalid_location_coordinates(
    sample_locations,
    pagination_metadata,
):
    sample_locations[0]["coordinates"]["latitude"] = 999

    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["locations_with_invalid_coordinates"] == 1
    assert summary["locations_with_valid_coordinates"] == 1


def test_mobility_distribution(
    sample_locations,
    pagination_metadata,
):
    third = deepcopy(sample_locations[0])
    third["id"] = 1003
    third["isMobile"] = None

    sample_locations[1]["isMobile"] = True
    sample_locations.append(third)

    summary = build_summary(
        extract_location_rows(sample_locations),
        extract_sensor_rows(sample_locations),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["stationary_locations"] == 1
    assert summary["mobile_locations"] == 1
    assert summary["unknown_mobility_locations"] == 1


def test_all_target_parameters(
    sample_location,
    pagination_metadata,
):
    sample_location["sensors"] = [
        {
            "id": 3000 + index,
            "parameter": {"name": parameter},
        }
        for index, parameter in enumerate(sorted(discovery.TARGET_PARAMETERS))
    ]

    summary = build_summary(
        extract_location_rows([sample_location]),
        extract_sensor_rows([sample_location]),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["locations_with_all_target_parameters"] == 1
    assert summary["total_embedded_sensors"] == 6


def test_unknown_provider_and_parameter(
    sample_location,
    pagination_metadata,
):
    sample_location["provider"] = None
    sample_location["sensors"] = [{"id": 2001}]

    summary = build_summary(
        extract_location_rows([sample_location]),
        extract_sensor_rows([sample_location]),
        [],
        pagination_metadata,
        RUN_ID,
    )

    assert summary["provider_location_counts"] == {"Unknown": 1}
    assert summary["parameter_sensor_counts"] == {"Unknown": 1}


def test_save_discovery_outputs(
    sample_locations,
    pagination_metadata,
):
    location_rows = extract_location_rows(sample_locations)
    sensor_rows = extract_sensor_rows(sample_locations)

    summary = build_summary(
        location_rows,
        sensor_rows,
        [],
        pagination_metadata,
        RUN_ID,
    )

    save_outputs(
        sample_locations,
        location_rows,
        sensor_rows,
        summary,
    )

    report_dir = discovery.REPORT_DIR

    inventory_path = report_dir / f"{RUN_ID}_locations_inventory.json"
    summary_path = report_dir / f"{RUN_ID}_station_discovery.json"
    locations_path = report_dir / f"{RUN_ID}_locations.csv"
    sensors_path = report_dir / f"{RUN_ID}_sensors.csv"

    assert inventory_path.exists()
    assert summary_path.exists()
    assert locations_path.exists()
    assert sensors_path.exists()

    with inventory_path.open(encoding="utf-8") as file:
        assert json.load(file) == sample_locations

    with summary_path.open(encoding="utf-8") as file:
        assert json.load(file) == summary

    locations_frame = pd.read_csv(locations_path, encoding="utf-8-sig")
    sensors_frame = pd.read_csv(sensors_path, encoding="utf-8-sig")

    assert len(locations_frame) == 2
    assert len(sensors_frame) == 4
    assert locations_frame["location_id"].is_unique
    assert sensors_frame["sensor_id"].is_unique

    assert locations_frame.iloc[0]["target_parameters"] == "pm10,pm25"

    assert sensors_frame.iloc[0]["units"] == "µg/m³"

    assert set(sensors_frame["location_id"]).issubset(set(locations_frame["location_id"]))
