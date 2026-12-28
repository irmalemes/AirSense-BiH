"""PostgreSQL analytical view definitions."""

HOURLY_ENVIRONMENT_SQL = """
CREATE OR REPLACE VIEW gold.hourly_environment AS
SELECT
    aq.city_id,
    c.name AS city_name,
    c.latitude,
    c.longitude,
    aq.timestamp_utc,
    aq.pm25,
    aq.pm10,
    aq.no2,
    aq.so2,
    aq.co,
    aq.o3,
    w.temperature,
    w.relative_humidity,
    w.wind_speed,
    w.wind_direction,
    w.precipitation,
    w.surface_pressure,
    aq.source_id AS air_quality_source,
    w.source_id AS weather_source
FROM silver.air_quality_hourly AS aq
JOIN silver.weather_hourly AS w
    ON aq.city_id = w.city_id
    AND aq.timestamp_utc = w.timestamp_utc
JOIN reference.cities AS c
    ON aq.city_id = c.id
WHERE aq.source_id = 'open_meteo_air_quality'
    AND w.source_id = 'open_meteo_weather_archive';
"""


DAILY_CITY_STATISTICS_SQL = """
CREATE OR REPLACE VIEW gold.daily_city_statistics AS
SELECT
    city_id,
    city_name,
    (timestamp_utc AT TIME ZONE 'UTC')::date AS date_utc,
    COUNT(*) AS available_hours,
    24 AS expected_hours,
    COUNT(*) / 24.0 * 100 AS coverage_pct,
    COUNT(*) = 24 AS is_complete,
    AVG(pm25) AS pm25_mean,
    MIN(pm25) AS pm25_min,
    MAX(pm25) AS pm25_max,
    STDDEV_POP(pm25) AS pm25_std,
    AVG(pm10) AS pm10_mean,
    MAX(pm10) AS pm10_max,
    AVG(no2) AS no2_mean,
    AVG(so2) AS so2_mean,
    AVG(co) AS co_mean,
    AVG(o3) AS o3_mean,
    AVG(temperature) AS temperature_mean,
    MIN(temperature) AS temperature_min,
    MAX(temperature) AS temperature_max,
    AVG(relative_humidity) AS humidity_mean,
    AVG(wind_speed) AS wind_speed_mean,
    SUM(precipitation) AS precipitation_total,
    AVG(surface_pressure) AS pressure_mean
FROM gold.hourly_environment
GROUP BY
    city_id,
    city_name,
    (timestamp_utc AT TIME ZONE 'UTC')::date;
"""


MONTHLY_CITY_STATISTICS_SQL = """
CREATE OR REPLACE VIEW gold.monthly_city_statistics AS
WITH monthly AS (
    SELECT
        city_id,
        city_name,
        DATE_TRUNC(
            'month',
            timestamp_utc AT TIME ZONE 'UTC'
        )::date AS month_utc,
        COUNT(*) AS available_hours,
        AVG(pm25) AS pm25_mean,
        MIN(pm25) AS pm25_min,
        MAX(pm25) AS pm25_max,
        STDDEV_POP(pm25) AS pm25_std,
        AVG(pm10) AS pm10_mean,
        AVG(no2) AS no2_mean,
        AVG(so2) AS so2_mean,
        AVG(co) AS co_mean,
        AVG(o3) AS o3_mean,
        AVG(temperature) AS temperature_mean,
        AVG(relative_humidity) AS humidity_mean,
        AVG(wind_speed) AS wind_speed_mean,
        SUM(precipitation) AS precipitation_total,
        AVG(surface_pressure) AS pressure_mean
    FROM gold.hourly_environment
    GROUP BY
        city_id,
        city_name,
        DATE_TRUNC(
            'month',
            timestamp_utc AT TIME ZONE 'UTC'
        )::date
),
coverage AS (
    SELECT
        monthly.*,
        (
            (month_utc + INTERVAL '1 month')::date
            - month_utc
        ) * 24 AS expected_hours
    FROM monthly
)
SELECT
    coverage.*,
    available_hours * 100.0
        / expected_hours AS coverage_pct,
    available_hours = expected_hours AS is_complete
FROM coverage;
"""


CITY_LATEST_SNAPSHOT_SQL = """
CREATE OR REPLACE VIEW gold.city_latest_snapshot AS
SELECT DISTINCT ON (city_id)
    city_id,
    city_name,
    latitude,
    longitude,
    timestamp_utc,
    pm25,
    pm10,
    no2,
    so2,
    co,
    o3,
    temperature,
    relative_humidity,
    wind_speed,
    wind_direction,
    precipitation,
    surface_pressure,
    air_quality_source,
    weather_source
FROM gold.hourly_environment
ORDER BY city_id, timestamp_utc DESC;
"""


OBSERVED_MODELLED_COMPARISON_SQL = """
CREATE OR REPLACE VIEW gold.observed_modelled_comparison AS
SELECT
    obs.city_id,
    c.name AS city_name,
    obs.sensor_id,
    obs.location_id,
    obs.timestamp_utc,
    obs.interval_end_utc,
    obs.station_latitude,
    obs.station_longitude,
    aq.grid_latitude,
    aq.grid_longitude,
    obs.pm25 AS observed_pm25,
    aq.pm25 AS modelled_pm25,
    aq.pm25 - obs.pm25 AS signed_error,
    ABS(aq.pm25 - obs.pm25) AS absolute_error,
    POWER(aq.pm25 - obs.pm25, 2) AS squared_error,
    obs.source_id AS observed_source,
    aq.source_id AS modelled_source
FROM silver.observed_pm25_hourly AS obs
JOIN silver.air_quality_hourly AS aq
    ON obs.city_id = aq.city_id
    AND obs.timestamp_utc = aq.timestamp_utc
JOIN reference.cities AS c
    ON obs.city_id = c.id
WHERE obs.is_valid IS TRUE
    AND obs.source_id = 'openaq'
    AND aq.source_id = 'open_meteo_air_quality';
"""


VIEW_DEFINITIONS = (
    ("hourly_environment", HOURLY_ENVIRONMENT_SQL),
    ("daily_city_statistics", DAILY_CITY_STATISTICS_SQL),
    ("monthly_city_statistics", MONTHLY_CITY_STATISTICS_SQL),
    ("city_latest_snapshot", CITY_LATEST_SNAPSHOT_SQL),
    (
        "observed_modelled_comparison",
        OBSERVED_MODELLED_COMPARISON_SQL,
    ),
)
