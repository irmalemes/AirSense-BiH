"""Database models for the AirSense BiH data platform."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from airsense.db.base import Base


class City(Base):
    """Geographic reference metadata."""

    __tablename__ = "cities"

    __table_args__ = (
        CheckConstraint(
            "latitude BETWEEN -90 AND 90",
            name="valid_latitude",
        ),
        CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name="valid_longitude",
        ),
        {"schema": "reference"},
    )

    id: Mapped[str] = mapped_column(String(50), primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    timezone: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class DataSource(Base):
    """Data source and provenance metadata."""

    __tablename__ = "data_sources"

    __table_args__ = (
        CheckConstraint(
            "data_type IN ('modelled', 'reanalysis', 'forecast', 'observed')",
            name="valid_data_type",
        ),
        {"schema": "reference"},
    )

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    provider: Mapped[str] = mapped_column(String(100), nullable=False)
    upstream_provider: Mapped[str | None] = mapped_column(String(100))
    data_type: Mapped[str] = mapped_column(String(30), nullable=False)
    endpoint: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default=text("false"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class RawResponse(Base):
    """Immutable source payload and retrieval metadata."""

    __tablename__ = "raw_responses"

    __table_args__ = (
        UniqueConstraint(
            "request_fingerprint",
            "payload_hash",
            name="uq_raw_request_payload",
        ),
        CheckConstraint(
            "end_date >= start_date",
            name="valid_date_range",
        ),
        Index(
            "ix_raw_source_city_period",
            "source_id",
            "city_id",
            "start_date",
            "end_date",
        ),
        {"schema": "bronze"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("reference.data_sources.id"),
        nullable=False,
    )
    city_id: Mapped[str] = mapped_column(
        ForeignKey("reference.cities.id"),
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    request_params: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    http_status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_time_ms: Mapped[float | None] = mapped_column(Float)
    response_size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class AirQualityHourly(Base):
    """Validated modelled hourly air quality concentrations."""

    __tablename__ = "air_quality_hourly"

    __table_args__ = (
        CheckConstraint(
            "pm25 >= 0 AND pm10 >= 0 AND no2 >= 0 AND so2 >= 0 AND co >= 0 AND o3 >= 0",
            name="nonnegative_concentrations",
        ),
        Index(
            "ix_air_quality_city_timestamp",
            "city_id",
            "timestamp_utc",
        ),
        {"schema": "silver"},
    )

    city_id: Mapped[str] = mapped_column(
        ForeignKey("reference.cities.id"),
        primary_key=True,
    )
    source_id: Mapped[str] = mapped_column(
        ForeignKey("reference.data_sources.id"),
        primary_key=True,
    )
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    pm25: Mapped[float] = mapped_column(Float, nullable=False)
    pm10: Mapped[float] = mapped_column(Float, nullable=False)
    no2: Mapped[float] = mapped_column(Float, nullable=False)
    so2: Mapped[float] = mapped_column(Float, nullable=False)
    co: Mapped[float] = mapped_column(Float, nullable=False)
    o3: Mapped[float] = mapped_column(Float, nullable=False)
    grid_latitude: Mapped[float | None] = mapped_column(Float)
    grid_longitude: Mapped[float | None] = mapped_column(Float)
    raw_response_id: Mapped[int] = mapped_column(
        ForeignKey("bronze.raw_responses.id"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class WeatherHourly(Base):
    """Validated hourly meteorological records."""

    __tablename__ = "weather_hourly"

    __table_args__ = (
        CheckConstraint(
            "relative_humidity BETWEEN 0 AND 100",
            name="valid_humidity",
        ),
        CheckConstraint(
            "wind_direction BETWEEN 0 AND 360",
            name="valid_wind_direction",
        ),
        CheckConstraint(
            "wind_speed >= 0 AND precipitation >= 0 AND surface_pressure > 0",
            name="valid_weather_ranges",
        ),
        Index(
            "ix_weather_city_timestamp",
            "city_id",
            "timestamp_utc",
        ),
        {"schema": "silver"},
    )

    city_id: Mapped[str] = mapped_column(
        ForeignKey("reference.cities.id"),
        primary_key=True,
    )
    source_id: Mapped[str] = mapped_column(
        ForeignKey("reference.data_sources.id"),
        primary_key=True,
    )
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    temperature: Mapped[float] = mapped_column(Float, nullable=False)
    relative_humidity: Mapped[float] = mapped_column(Float, nullable=False)
    wind_speed: Mapped[float] = mapped_column(Float, nullable=False)
    wind_direction: Mapped[float] = mapped_column(Float, nullable=False)
    precipitation: Mapped[float] = mapped_column(Float, nullable=False)
    surface_pressure: Mapped[float] = mapped_column(Float, nullable=False)
    grid_latitude: Mapped[float | None] = mapped_column(Float)
    grid_longitude: Mapped[float | None] = mapped_column(Float)
    raw_response_id: Mapped[int] = mapped_column(
        ForeignKey("bronze.raw_responses.id"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ObservedPM25Hourly(Base):
    """Observed station measurements, separate from modelled data."""

    __tablename__ = "observed_pm25_hourly"

    __table_args__ = (
        CheckConstraint(
            "NOT is_valid OR (pm25 IS NOT NULL AND pm25 >= 0 AND has_source_flags IS FALSE)",
            name="valid_observation",
        ),
        Index(
            "ix_observed_city_timestamp",
            "city_id",
            "timestamp_utc",
        ),
        {"schema": "silver"},
    )

    source_id: Mapped[str] = mapped_column(
        ForeignKey("reference.data_sources.id"),
        primary_key=True,
    )
    sensor_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    timestamp_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    city_id: Mapped[str] = mapped_column(
        ForeignKey("reference.cities.id"),
        nullable=False,
    )
    location_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    interval_end_utc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pm25: Mapped[float | None] = mapped_column(Float)
    station_latitude: Mapped[float] = mapped_column(Float, nullable=False)
    station_longitude: Mapped[float] = mapped_column(Float, nullable=False)
    has_source_flags: Mapped[bool | None] = mapped_column(Boolean)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    quality_details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    raw_response_id: Mapped[int] = mapped_column(
        ForeignKey("bronze.raw_responses.id"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class PipelineRun(Base):
    """Persistent pipeline execution and monitoring metadata."""

    __tablename__ = "pipeline_runs"

    __table_args__ = (
        CheckConstraint(
            "status IN ('running', 'success', 'failed', 'partial')",
            name="valid_run_status",
        ),
        Index(
            "ix_pipeline_started_at",
            "started_at",
        ),
        {"schema": "monitoring"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    flow_name: Mapped[str] = mapped_column(String(100), nullable=False)
    external_run_id: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rows_received: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    rows_loaded: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    rows_rejected: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
        server_default=text("0"),
    )
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    error_message: Mapped[str | None] = mapped_column(Text)
