"""Tests for deterministic historical backfill planning."""

import json
from datetime import date, timedelta

import pandas as pd
import pytest
from scripts import plan_historical_backfill as planner
from scripts.plan_historical_backfill import (
    build_backfill_plan,
    build_plan_summary,
    calculate_hours,
    generate_monthly_chunks,
    load_yaml,
    save_plan,
)

AIR_QUALITY = "open_meteo_air_quality"
WEATHER = "open_meteo_weather_archive"


@pytest.fixture
def project_config():
    """Load the actual project configuration."""
    cities = load_yaml(planner.CONFIG_DIR / "cities.yaml")["cities"]

    sources = load_yaml(planner.CONFIG_DIR / "sources.yaml")["sources"]

    config = load_yaml(planner.CONFIG_DIR / "backfill.yaml")

    return cities, sources, config


@pytest.fixture
def tasks(project_config):
    """Generate the configured historical backfill plan."""
    return build_backfill_plan(*project_config)


@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    """Redirect generated reports to a temporary directory."""
    report_dir = tmp_path / "reports"

    monkeypatch.setattr(
        planner,
        "PROJECT_ROOT",
        tmp_path,
    )

    monkeypatch.setattr(
        planner,
        "REPORT_DIR",
        report_dir,
    )

    return report_dir


@pytest.mark.parametrize(
    ("start_date", "end_date", "expected"),
    [
        ("2024-01-01", "2024-01-01", 24),
        ("2024-01-01", "2024-01-31", 744),
        ("2024-02-01", "2024-02-29", 696),
        ("2025-02-01", "2025-02-28", 672),
        ("2024-04-01", "2024-04-30", 720),
        ("2024-01-01", "2024-12-31", 8784),
        ("2025-01-01", "2025-12-31", 8760),
        ("2024-01-01", "2025-12-31", 17544),
    ],
)
def test_calculate_hours(
    start_date,
    end_date,
    expected,
):
    assert (
        calculate_hours(
            start_date,
            end_date,
        )
        == expected
    )


@pytest.mark.parametrize(
    "function",
    [
        calculate_hours,
        generate_monthly_chunks,
    ],
)
def test_reversed_date_range(function):
    with pytest.raises(
        ValueError,
        match="End date cannot precede start date",
    ):
        function("2025-01-01", "2024-01-01")


@pytest.mark.parametrize(
    "function",
    [
        calculate_hours,
        generate_monthly_chunks,
    ],
)
def test_invalid_calendar_date(function):
    with pytest.raises(ValueError):
        function("2025-02-29", "2025-03-01")


def test_single_day_chunk():
    assert generate_monthly_chunks(
        "2024-02-29",
        "2024-02-29",
    ) == [
        ("2024-02-29", "2024-02-29"),
    ]


def test_single_month_chunk():
    assert generate_monthly_chunks(
        "2024-01-01",
        "2024-01-31",
    ) == [
        ("2024-01-01", "2024-01-31"),
    ]


def test_partial_month_chunks():
    chunks = generate_monthly_chunks(
        "2024-01-15",
        "2024-03-10",
    )

    assert chunks == [
        ("2024-01-15", "2024-01-31"),
        ("2024-02-01", "2024-02-29"),
        ("2024-03-01", "2024-03-10"),
    ]


def test_year_boundary():
    chunks = generate_monthly_chunks(
        "2024-12-15",
        "2025-01-15",
    )

    assert chunks == [
        ("2024-12-15", "2024-12-31"),
        ("2025-01-01", "2025-01-15"),
    ]


def test_full_backfill_chunks():
    chunks = generate_monthly_chunks(
        "2024-01-01",
        "2025-12-31",
    )

    assert len(chunks) == 24

    assert chunks[0] == (
        "2024-01-01",
        "2024-01-31",
    )

    assert chunks[-1] == (
        "2025-12-01",
        "2025-12-31",
    )


def test_chunks_have_no_gaps_or_overlaps():
    chunks = generate_monthly_chunks(
        "2024-01-01",
        "2025-12-31",
    )

    for previous, current in zip(
        chunks,
        chunks[1:],
        strict=False,
    ):
        previous_end = date.fromisoformat(previous[1])

        current_start = date.fromisoformat(current[0])

        assert current_start == (previous_end + timedelta(days=1))


def test_chunk_hours_equal_full_interval():
    chunks = generate_monthly_chunks(
        "2024-01-01",
        "2025-12-31",
    )

    total_hours = sum(calculate_hours(start, end) for start, end in chunks)

    assert total_hours == 17544


def test_full_plan_task_count(tasks):
    assert len(tasks) == 480


def test_unique_task_identifiers(tasks):
    task_ids = [task["task_id"] for task in tasks]

    assert len(task_ids) == len(set(task_ids))


def test_unique_composite_keys(tasks):
    keys = {
        (
            task["city_id"],
            task["source"],
            task["start_date"],
            task["end_date"],
        )
        for task in tasks
    }

    assert len(keys) == 480


def test_deterministic_plan(project_config):
    first = build_backfill_plan(*project_config)
    second = build_backfill_plan(*project_config)

    assert first == second


def test_city_order_does_not_change_plan(
    project_config,
):
    cities, sources, config = project_config

    first = build_backfill_plan(
        cities,
        sources,
        config,
    )

    second = build_backfill_plan(
        list(reversed(cities)),
        sources,
        config,
    )

    assert first == second


def test_all_cities_are_included(
    tasks,
    project_config,
):
    cities, _, _ = project_config

    expected = {city["id"] for city in cities}

    actual = {task["city_id"] for task in tasks}

    assert actual == expected
    assert len(actual) == 10


def test_source_distribution(tasks):
    counts = {
        source: sum(task["source"] == source for task in tasks) for source in (AIR_QUALITY, WEATHER)
    }

    assert counts == {
        AIR_QUALITY: 240,
        WEATHER: 240,
    }


def test_tasks_per_city_source(tasks):
    frame = pd.DataFrame(tasks)

    counts = frame.groupby(["city_id", "source"]).size()

    assert len(counts) == 20
    assert (counts == 24).all()


def test_all_tasks_are_planned(tasks):
    assert {task["status"] for task in tasks} == {"planned"}


def test_all_tasks_use_utc(tasks):
    assert {task["timezone"] for task in tasks} == {"UTC"}


def test_expected_values_per_task(tasks):
    for task in tasks:
        assert task["variable_count"] == 6

        assert task["expected_values"] == (task["expected_hours"] * task["variable_count"])


def test_air_quality_source_metadata(tasks):
    air_quality_tasks = [task for task in tasks if task["source"] == AIR_QUALITY]

    assert len(air_quality_tasks) == 240

    for task in air_quality_tasks:
        assert task["domain"] == "cams_europe"
        assert task["model"] is None
        assert task["data_type"] == "modelled"


def test_weather_source_metadata(tasks):
    weather_tasks = [task for task in tasks if task["source"] == WEATHER]

    assert len(weather_tasks) == 240

    for task in weather_tasks:
        assert task["model"] == "era5"
        assert task["domain"] is None
        assert task["data_type"] == "reanalysis"


def test_requested_coordinates(
    tasks,
    project_config,
):
    cities, _, _ = project_config

    city_lookup = {city["id"]: city for city in cities}

    for task in tasks:
        city = city_lookup[task["city_id"]]

        assert task["latitude"] == city["latitude"]
        assert task["longitude"] == city["longitude"]


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        (
            "timezone",
            "Europe/Sarajevo",
            "requires UTC",
        ),
        (
            "frequency",
            "daily",
            "Only hourly",
        ),
        (
            "chunk_strategy",
            "weekly",
            "Unsupported chunk strategy",
        ),
        (
            "city_selection",
            "manual",
            "Unsupported city selection",
        ),
    ],
)
def test_invalid_backfill_configuration(
    project_config,
    field,
    value,
    message,
):
    cities, sources, config = project_config

    config["backfill"][field] = value

    with pytest.raises(ValueError, match=message):
        build_backfill_plan(
            cities,
            sources,
            config,
        )


def test_empty_city_configuration(
    project_config,
):
    _, sources, config = project_config

    with pytest.raises(
        ValueError,
        match="No cities configured",
    ):
        build_backfill_plan(
            [],
            sources,
            config,
        )


def test_duplicate_city_identifiers(
    project_config,
):
    cities, sources, config = project_config

    cities.append(cities[0].copy())

    with pytest.raises(
        ValueError,
        match="Duplicate city identifiers",
    ):
        build_backfill_plan(
            cities,
            sources,
            config,
        )


def test_no_enabled_historical_sources(
    project_config,
):
    cities, sources, config = project_config

    for settings in config["backfill"]["sources"].values():
        settings["enabled"] = False

    with pytest.raises(
        ValueError,
        match="No historical sources enabled",
    ):
        build_backfill_plan(
            cities,
            sources,
            config,
        )


def test_disabled_source_in_global_config(
    project_config,
):
    cities, sources, config = project_config

    sources[AIR_QUALITY]["enabled"] = False

    with pytest.raises(
        ValueError,
        match="Source is disabled",
    ):
        build_backfill_plan(
            cities,
            sources,
            config,
        )


def test_empty_source_variables(
    project_config,
):
    cities, sources, config = project_config

    sources[AIR_QUALITY]["hourly_variables"] = []

    with pytest.raises(
        ValueError,
        match="No variables configured",
    ):
        build_backfill_plan(
            cities,
            sources,
            config,
        )


def test_duplicate_source_variables(
    project_config,
):
    cities, sources, config = project_config

    variables = sources[AIR_QUALITY]["hourly_variables"]

    variables.append(variables[0])

    with pytest.raises(
        ValueError,
        match="Duplicate variables",
    ):
        build_backfill_plan(
            cities,
            sources,
            config,
        )


def test_single_enabled_source(
    project_config,
):
    cities, sources, config = project_config

    config["backfill"]["sources"][WEATHER]["enabled"] = False

    tasks = build_backfill_plan(
        cities,
        sources,
        config,
    )

    assert len(tasks) == 240

    assert {task["source"] for task in tasks} == {AIR_QUALITY}


def test_plan_summary(
    tasks,
    project_config,
):
    _, _, config = project_config

    summary = build_plan_summary(
        tasks,
        config,
    )

    assert summary["city_count"] == 10
    assert summary["source_count"] == 2
    assert summary["chunks_per_city_source"] == 24
    assert summary["hours_per_city"] == 17544
    assert summary["planned_requests"] == 480
    assert summary["unique_task_ids"] == 480

    assert summary["expected_source_hourly_records"] == 350880

    assert summary["potential_city_hour_rows"] == 175440
    assert summary["expected_numeric_values"] == 2105280


def test_summary_source_metrics(
    tasks,
    project_config,
):
    _, _, config = project_config

    summary = build_plan_summary(
        tasks,
        config,
    )

    for source in (AIR_QUALITY, WEATHER):
        assert summary["source_metrics"][source] == {
            "planned_requests": 240,
            "expected_hourly_records": 175440,
            "expected_values": 1052640,
        }


def test_summary_rejects_duplicate_tasks(
    tasks,
    project_config,
):
    _, _, config = project_config

    tasks.append(tasks[0].copy())

    with pytest.raises(
        ValueError,
        match="Duplicate backfill task identifiers",
    ):
        build_plan_summary(
            tasks,
            config,
        )


def test_dry_run_does_not_claim_availability(
    tasks,
    project_config,
):
    _, _, config = project_config

    summary = build_plan_summary(
        tasks,
        config,
    )

    assert summary["execution_mode"] == "dry_run"
    assert summary["executed_requests"] == 0
    assert summary["availability_verified"] is False


def test_save_plan(
    tasks,
    project_config,
    isolated_storage,
):
    _, _, config = project_config

    summary = build_plan_summary(
        tasks,
        config,
    )

    save_plan(tasks, summary)

    plan_path = isolated_storage / "historical_backfill_plan.json"

    summary_path = isolated_storage / "historical_backfill_plan_summary.json"

    csv_path = isolated_storage / "historical_backfill_plan.csv"

    assert plan_path.is_file()
    assert summary_path.is_file()
    assert csv_path.is_file()

    saved_tasks = json.loads(plan_path.read_text(encoding="utf-8"))

    saved_summary = json.loads(summary_path.read_text(encoding="utf-8"))

    frame = pd.read_csv(csv_path)

    assert saved_tasks == tasks
    assert saved_summary == summary

    assert len(frame) == 480
    assert frame["task_id"].is_unique

    assert frame["expected_hours"].sum() == 350880
    assert frame["expected_values"].sum() == 2105280

    assert frame["hourly_variables"].str.split(",").str.len().eq(6).all()
