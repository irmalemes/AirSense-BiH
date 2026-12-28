"""Core database architecture tests."""

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from airsense.core.config import Settings
from airsense.db.base import Base
from airsense.db.models import (
    AirQualityHourly,
    ObservedPM25Hourly,
    RawResponse,
    WeatherHourly,
)


def test_database_url():
    settings = Settings(
        postgres_db="test_db",
        postgres_user="test_user",
        postgres_password="test_password",
        postgres_host="localhost",
        postgres_port=5433,
    )

    url = settings.database_url

    assert url.drivername == "postgresql+psycopg"
    assert url.database == "test_db"
    assert url.port == 5433
    assert "test_password" not in str(url)


def test_expected_database_tables():
    assert set(Base.metadata.tables) == {
        "reference.cities",
        "reference.data_sources",
        "bronze.raw_responses",
        "silver.air_quality_hourly",
        "silver.weather_hourly",
        "silver.observed_pm25_hourly",
        "monitoring.pipeline_runs",
    }


@pytest.mark.parametrize(
    "model",
    [AirQualityHourly, WeatherHourly],
)
def test_hourly_composite_primary_key(model):
    columns = {column.name for column in model.__table__.primary_key.columns}

    assert columns == {
        "city_id",
        "source_id",
        "timestamp_utc",
    }


def test_observed_primary_key():
    columns = {column.name for column in (ObservedPM25Hourly.__table__.primary_key.columns)}

    assert columns == {
        "source_id",
        "sensor_id",
        "timestamp_utc",
    }


def test_bronze_payload_uses_jsonb():
    assert RawResponse.__table__.c.payload.type.__class__.__name__ == "JSONB"


def test_bronze_deduplication_constraint():
    names = {constraint.name for constraint in RawResponse.__table__.constraints}

    assert "uq_raw_request_payload" in names


@pytest.mark.parametrize(
    "table_name",
    [
        "bronze.raw_responses",
        "silver.air_quality_hourly",
        "silver.weather_hourly",
        "silver.observed_pm25_hourly",
    ],
)
def test_postgresql_ddl_compilation(table_name):
    table = Base.metadata.tables[table_name]

    ddl = str(CreateTable(table).compile(dialect=postgresql.dialect()))

    assert "CREATE TABLE" in ddl


@pytest.mark.parametrize(
    "model",
    [
        AirQualityHourly,
        WeatherHourly,
        ObservedPM25Hourly,
    ],
)
def test_timestamp_is_timezone_aware(model):
    assert model.__table__.c.timestamp_utc.type.timezone
