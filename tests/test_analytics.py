"""Tests for analytical SQL definitions."""

import pytest

from airsense.analytics.views import (
    CITY_LATEST_SNAPSHOT_SQL,
    DAILY_CITY_STATISTICS_SQL,
    HOURLY_ENVIRONMENT_SQL,
    MONTHLY_CITY_STATISTICS_SQL,
    OBSERVED_MODELLED_COMPARISON_SQL,
    VIEW_DEFINITIONS,
)


def test_expected_view_count():
    assert len(VIEW_DEFINITIONS) == 5


def test_unique_view_names():
    names = [name for name, _ in VIEW_DEFINITIONS]
    assert len(names) == len(set(names))


@pytest.mark.parametrize(
    ("name", "statement"),
    VIEW_DEFINITIONS,
)
def test_view_schema(name, statement):
    assert f"CREATE OR REPLACE VIEW gold.{name}" in statement


def test_hourly_join_uses_city_and_timestamp():
    assert "aq.city_id = w.city_id" in HOURLY_ENVIRONMENT_SQL
    assert "aq.timestamp_utc = w.timestamp_utc" in HOURLY_ENVIRONMENT_SQL


def test_hourly_view_filters_sources():
    assert "open_meteo_air_quality" in HOURLY_ENVIRONMENT_SQL
    assert "open_meteo_weather_archive" in HOURLY_ENVIRONMENT_SQL


def test_daily_coverage_metadata():
    assert "available_hours" in DAILY_CITY_STATISTICS_SQL
    assert "expected_hours" in DAILY_CITY_STATISTICS_SQL
    assert "coverage_pct" in DAILY_CITY_STATISTICS_SQL
    assert "is_complete" in DAILY_CITY_STATISTICS_SQL


def test_daily_uses_utc():
    assert "AT TIME ZONE 'UTC'" in DAILY_CITY_STATISTICS_SQL


def test_monthly_uses_hourly_data():
    assert "FROM gold.hourly_environment" in MONTHLY_CITY_STATISTICS_SQL


def test_monthly_dynamic_calendar_length():
    assert "INTERVAL '1 month'" in MONTHLY_CITY_STATISTICS_SQL


def test_latest_snapshot_ordering():
    assert "DISTINCT ON (city_id)" in CITY_LATEST_SNAPSHOT_SQL
    assert "ORDER BY city_id, timestamp_utc DESC" in CITY_LATEST_SNAPSHOT_SQL


def test_comparison_excludes_invalid_observations():
    assert "obs.is_valid IS TRUE" in OBSERVED_MODELLED_COMPARISON_SQL


def test_comparison_error_direction():
    assert "aq.pm25 - obs.pm25 AS signed_error" in OBSERVED_MODELLED_COMPARISON_SQL


def test_view_dependency_order():
    names = [name for name, _ in VIEW_DEFINITIONS]

    assert names.index("hourly_environment") < names.index("daily_city_statistics")

    assert names.index("hourly_environment") < names.index("monthly_city_statistics")

    assert names.index("hourly_environment") < names.index("city_latest_snapshot")
