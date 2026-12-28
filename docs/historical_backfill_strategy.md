
# Historical Data Backfill Strategy

## 1. Overview

AirSense BiH is an environmental intelligence and air quality
analytics platform designed to integrate historical air quality
and meteorological data for cities in Bosnia and Herzegovina.

This document defines the historical data acquisition strategy,
discovery results, planned ingestion workload, data quality
requirements, architectural decisions, and known limitations.

The historical discovery and backfill planning stages have been
completed. Full historical ingestion has not yet been executed.

## 2. Objectives

The historical backfill is intended to:

- Establish a reproducible two-year environmental dataset.
- Provide hourly air quality and meteorological records.
- Support historical pollution analysis and seasonal comparisons.
- Enable city-level environmental intelligence.
- Establish a foundation for PM2.5 forecasting.
- Support pollution event detection.
- Preserve data provenance and source transparency.
- Enable reliable and reproducible data engineering workflows.

## 3. Geographic Coverage

The initial geographic scope includes ten cities:

| City ID | City |
|---|---|
| sarajevo | Sarajevo |
| tuzla | Tuzla |
| zenica | Zenica |
| banja_luka | Banja Luka |
| mostar | Mostar |
| vitez | Vitez |
| travnik | Travnik |
| bihac | Bihać |
| visoko | Visoko |
| kakanj | Kakanj |

City reference coordinates are maintained in
`configs/cities.yaml`.

These coordinates represent geographic reference locations,
not verified air quality monitoring station locations.

## 4. Historical Data Sources

### 4.1. Air Quality

- Provider: Open-Meteo
- Upstream data provider: CAMS
- Requested domain: `cams_europe`
- Data classification: Modelled air quality
- Temporal resolution: Hourly
- Request timezone: UTC

API endpoint:

https://air-quality-api.open-meteo.com/v1/air-quality

Requested variables:

| Variable | Unit |
|---|---|
| pm2_5 | μg/m³ |
| pm10 | μg/m³ |
| nitrogen_dioxide | μg/m³ |
| sulphur_dioxide | μg/m³ |
| carbon_monoxide | μg/m³ |
| ozone | μg/m³ |

CAMS-derived concentrations are modelled environmental
estimates and must not be represented as direct measurements
from ground-level monitoring stations.

The requested domain identifies the selected geographical
model domain. It does not independently establish the exact
upstream product version or processing lineage for every
historical timestamp.

### 4.2. Meteorological Data

- Provider: Open-Meteo
- Requested model: ERA5
- Data classification: Reanalysis
- Temporal resolution: Hourly
- Request timezone: UTC

API endpoint:

https://archive-api.open-meteo.com/v1/archive

Requested variables:

| Variable | Unit |
|---|---|
| temperature_2m | °C |
| relative_humidity_2m | % |
| wind_speed_10m | km/h |
| wind_direction_10m | ° |
| precipitation | mm |
| surface_pressure | hPa |

ERA5 provides historical meteorological reanalysis data.

Reanalysis data must not be confused with weather forecasts
that were available at a historical prediction time.

### 4.3. Observed Station Data

Observed air quality measurements are outside the scope
of the initial modelled historical backfill.

OpenAQ and European Environment Agency data sources will
be investigated separately.

Any future integration must preserve the distinction between:

- Modelled air quality
- Observed station measurements
- Meteorological reanalysis
- Meteorological forecasts

## 5. Historical Time Range

The initial historical backfill uses a fixed date interval.

| Parameter | Value |
|---|---|
| Start date | 2024-01-01 |
| End date | 2025-12-31 |
| Calendar days | 731 |
| Hours per city | 17,544 |
| Frequency | Hourly |
| Storage timezone | UTC |
| Presentation timezone | Europe/Sarajevo |

A fixed historical interval was selected to improve
reproducibility and simplify dataset versioning.

The interval includes the leap year 2024.

Data after December 2025 will be handled through a separate
catch-up and incremental ingestion strategy.

## 6. Historical Availability Discovery

### 6.1. Discovery Methodology

Historical availability was evaluated across ten cities,
two historical sources, and four non-overlapping periods.

| Period | Start date | End date | Hours |
|---|---|---|---:|
| P1 | 2024-01-01 | 2024-01-07 | 168 |
| P2 | 2024-02-28 | 2024-03-01 | 72 |
| P3 | 2024-07-01 | 2024-07-07 | 168 |
| P4 | 2025-12-25 | 2025-12-31 | 168 |

The selected periods cover winter conditions, summer
conditions, leap-day handling, and the end of the planned
historical interval.

The discovery sample contains 576 distinct expected
hourly timestamps per city and source.

These periods are discontinuous and must not be treated
as a continuous time series for lag or rolling feature
generation.

### 6.2. Verified Discovery Results

Historical discovery was executed successfully across
all expected city-source-period combinations.

| Metric | Verified result |
|---|---:|
| Cities | 10 |
| Historical sources | 2 |
| Discovery periods | 4 |
| Expected combinations | 80 |
| Successful combinations | 80 |
| Success rate | 100% |
| Returned source-hour records | 11,520 |
| Matched source-hour records | 11,520 |
| Valid numeric values | 69,120 |
| Temporal coverage | 100% |
| Numeric completeness | 100% |
| Exact timestamp matches | 80 |
| Valid schemas | 80 |
| Quality-passed requests | 80 |
| Failed requests | 0 |
| Quality warnings | 0 |
| Unchecked requests | 0 |
| Missing combinations | 0 |
| Duplicate combinations | 0 |
| Unexpected combinations | 0 |

These results apply only to the selected discovery sample.

### 6.3. Data Quality Results

| Quality metric | Detected issues |
|---|---:|
| Missing values | 0 |
| Invalid numeric values | 0 |
| Physical range violations | 0 |
| Missing expected hours | 0 |
| Duplicate timestamps | 0 |
| Invalid timestamps | 0 |
| Unexpected hours | 0 |

All 80 historical discovery requests were evaluated by
the implemented historical validation logic.

Passing these checks establishes structural completeness
and consistency within the tested sample.

It does not establish the scientific accuracy of the
modelled pollutant concentrations.

### 6.4. Source-Level Results

| Source | Requests | Source-hour records | Valid values |
|---|---:|---:|---:|
| CAMS Europe | 40 | 5,760 | 34,560 |
| ERA5 | 40 | 5,760 | 34,560 |
| Total | 80 | 11,520 | 69,120 |

### 6.5. Observed API Response Latency

| Source | Mean latency | Median latency |
|---|---:|---:|
| CAMS Europe | 234.22 ms | 139.22 ms |
| ERA5 | 154.25 ms | 59.49 ms |

These measurements describe the historical discovery
experiment only.

They are not production performance guarantees and
should not be extrapolated directly to full-month
historical requests.

### 6.6. Temporal Alignment Pilot

A historical temporal alignment experiment was performed
for Sarajevo.

| Metric | Result |
|---|---:|
| Air quality records | 576 |
| Weather records | 576 |
| Matched hourly records | 576 |
| Air-quality-only records | 0 |
| Weather-only records | 0 |
| Duplicate timestamps | 0 |
| Missing values after alignment | 0 |
| Numeric variables | 12 |
| Valid numeric values | 6,912 |

The pilot confirms that the selected historical sources
can be aligned using UTC timestamps for the tested
Sarajevo sample.

Equivalent raw-data joins across all cities and the
complete historical interval remain future work.

## 7. Planned Backfill Workload

The theoretical dataset size is calculated from the
configured cities, sources, variables, and date range.

| Metric | Planned volume |
|---|---:|
| Cities | 10 |
| Historical sources | 2 |
| Hours per city | 17,544 |
| Variables per city-hour | 12 |
| Potential city-hour rows | 175,440 |
| Potential source-hour records | 350,880 |
| Potential numeric values | 2,105,280 |

The discovery sample represents approximately 3.2832%
of the planned historical numeric value count.

The remaining historical availability has not yet
been verified.

All planned dataset volumes are theoretical estimates
until ingestion and validation have been completed.

## 8. Monthly Chunking Strategy

The historical interval is divided into inclusive
calendar-month chunks.

Each logical ingestion task represents:

    city_id + source + start_date + end_date

The planned workload consists of:

    24 months x 10 cities x 2 sources = 480 tasks

| Source | Planned tasks | Expected source-hour records |
|---|---:|---:|
| CAMS Europe | 240 | 175,440 |
| ERA5 | 240 | 175,440 |
| Total | 480 | 350,880 |

Monthly chunking was selected to:

- Limit individual response sizes.
- Enable independent retries.
- Simplify temporal coverage validation.
- Support resumable historical ingestion.
- Reduce the impact of individual request failures.
- Improve ingestion progress tracking.

Calendar-aware chunk generation accounts for variable
month lengths and leap years.

The generated intervals must not contain gaps or overlaps.

The logical task count does not represent a guaranteed
API billing or quota consumption count.

Provider-specific request weighting, usage restrictions,
and retry attempts may increase actual API consumption.

## 9. Deterministic Task Identification

Each planned task receives a deterministic identifier.

Example:

    sarajevo__open_meteo_air_quality__2024-01-01__2024-01-31

Task identifiers are generated from:

- City identifier
- Source identifier
- Start date
- End date

Identical input configurations generate identical
task lists and identifiers.

The identifier provides a foundation for tracking
historical ingestion progress.

Production idempotency will additionally require
database constraints, ingestion state management,
and request configuration versioning.

A change in model selection, variables, coordinates,
or processing configuration must be handled explicitly
rather than silently treated as an identical request.

## 10. Backfill Execution Strategy

The initial execution configuration is maintained in
`configs/backfill.yaml`.

| Parameter | Initial value |
|---|---|
| Maximum concurrent requests | 1 |
| Request interval | 2 seconds |
| Request timeout | 60 seconds |
| Maximum retries | 3 |
| Initial retry backoff | 2 seconds |
| Exponential backoff | Enabled |
| Respect Retry-After | Enabled |
| Resume failed chunks | Enabled |

These settings are provisional.

Provider usage policies and actual request limits must
be verified before full historical ingestion begins.

Transient network failures, timeouts, rate limiting,
and retryable server errors should be handled through
bounded retries.

Permanent client errors should not be retried
indefinitely.

The execution pipeline should support resumability
without silently skipping incomplete historical chunks.

These execution mechanisms are planned functionality
and have not yet been implemented.

## 11. Target Data Architecture

The historical ingestion pipeline will follow a
Bronze-Silver-Gold data architecture.

### 11.1. Bronze Layer

Responsibilities:

- Preserve original API response payloads.
- Store request parameters and source identifiers.
- Preserve requested and returned coordinates.
- Record retrieval timestamps.
- Record HTTP response metadata.
- Track ingestion attempts and task identifiers.
- Preserve source and model provenance.

Raw payloads should remain available for auditing
and reproducible reprocessing.

### 11.2. Silver Layer

Responsibilities:

- Parse and standardize hourly records.
- Normalize timestamps to UTC.
- Validate expected variables and units.
- Detect missing and duplicate timestamps.
- Validate numeric values and physical ranges.
- Preserve source classification.
- Apply database uniqueness constraints.
- Quarantine invalid or incomplete data.

### 11.3. Gold Layer

Responsibilities:

- Align air quality and weather records.
- Generate city-level analytical datasets.
- Calculate temporal aggregations.
- Generate forecasting features.
- Support pollution event analysis.
- Provide analytics-ready data for application services.

The target storage platform is PostgreSQL.

The target orchestration platform is Prefect.

The database architecture, ingestion services, and
orchestration workflows will be implemented in
subsequent project phases.

## 12. Data Quality Policy

The historical pipeline must evaluate:

- Exact expected timestamp coverage
- Timestamp uniqueness
- Chronological ordering
- Expected variable availability
- Expected measurement units
- UTC offset consistency
- Numeric validity and finiteness
- Physical range constraints
- Missing values
- Source metadata consistency

Extreme but physically plausible pollution values
must not be automatically removed.

Missing values must not be silently replaced with zero.

Automatic imputation is disabled for the initial
historical backfill validation process.

Invalid chunks should be preserved for investigation
and excluded from validated downstream datasets
until the relevant quality issue is resolved.

The final production implementation must distinguish
missing, invalid, unchecked, and quarantined data.

## 13. Spatial and Temporal Considerations

### 13.1. Spatial Resolution

Modelled environmental data represents values associated
with model grid locations.

Requested city coordinates and returned model coordinates
may differ.

Different cities may be influenced by the same or nearby
model grid cells.

The dataset must not imply street-level or station-level
measurement precision.

### 13.2. Temporal Standardization

UTC will be used for storage and temporal joins.

Local time conversion will be performed for presentation
and relevant analytical features.

This avoids ambiguity caused by daylight saving time
transitions.

### 13.3. Temporal Alignment

Air quality and meteorological data will be aligned
using city identifiers and UTC timestamps.

Temporal joins must validate uniqueness and report
unmatched records.

Matching timestamps do not imply that the sources
represent identical spatial grid locations.

## 14. Machine Learning Considerations

Historical datasets will support future PM2.5 forecasting
and pollution event detection.

Forecasting evaluation must preserve chronological
ordering and prevent data leakage.

The following principles will be applied:

- Use chronological training and evaluation splits.
- Generate lag features using past information only.
- Prevent rolling features from crossing missing periods.
- Fit preprocessing transformations on training data.
- Evaluate against persistence and seasonal baselines.
- Avoid using future realized weather as a predictor
  when that information would not have been available
  at the forecast origin.

Historical meteorological reanalysis may support
retrospective analysis and lagged weather features.

Forecast-based evaluation must use weather information
that would have been available at prediction time.

Forecasting performance has not yet been evaluated.

## 15. Backfill Completion Criteria

The historical backfill will be considered complete
only when:

1. All expected ingestion tasks are accounted for.
2. All configured cities and sources are covered.
3. Raw payloads and request metadata are preserved.
4. Failed or invalid chunks are explicitly tracked.
5. Silver-layer validation has been completed.
6. Duplicate records have been prevented or resolved.
7. Expected temporal coverage has been verified.
8. Air quality and weather alignment has been evaluated.
9. Unresolved quality issues are documented.
10. A final historical coverage report is generated.

Successful HTTP responses alone are not sufficient
to establish backfill completion.

## 16. Implemented Discovery and Planning Tools

| Script | Responsibility |
|---|---|
| `scripts/probe_open_meteo.py` | API connectivity and schema discovery |
| `scripts/consolidate_discovery.py` | Connectivity report consolidation |
| `scripts/probe_historical_availability.py` | Historical availability validation |
| `scripts/consolidate_historical_discovery.py` | Historical coverage consolidation |
| `scripts/plan_historical_backfill.py` | Deterministic dry-run backfill planning |

The planner generates the expected historical workload
without making API requests.

Run the planner with:

    python -m scripts.plan_historical_backfill

Generated outputs:

- `data/reports/historical/historical_backfill_plan.json`
- `data/reports/historical/historical_backfill_plan_summary.json`
- `data/reports/historical/historical_backfill_plan.csv`

The generated data and reports are excluded from Git.

## 17. Automated Testing

At the completion of historical backfill planner testing,
the project contains 185 passing automated test cases.

| Test category | Passing cases |
|---|---:|
| Project setup | 4 |
| Source discovery | 13 |
| Discovery consolidation | 17 |
| Historical availability | 62 |
| Historical consolidation | 40 |
| Backfill planning | 49 |
| Total | 185 |

Coverage snapshot:

| Script | Branch-inclusive coverage |
|---|---:|
| consolidate_discovery.py | 54% |
| consolidate_historical_discovery.py | 61% |
| plan_historical_backfill.py | 82% |
| probe_historical_availability.py | 55% |
| probe_open_meteo.py | 35% |
| Total | 56% |

The test suite passed with warnings treated as errors.

Run the tests with:

    python -m pytest -q -W error

Run coverage analysis with:

    python -m pytest --cov=scripts --cov-report=term-missing -q -W error

Coverage metrics describe the current discovery and
planning scripts, not the future production platform.

## 18. Known Limitations

- Full historical availability remains unverified.
- Historical discovery covers only selected periods.
- Modelled concentrations are not direct station measurements.
- Model grid resolution limits local spatial precision.
- Exact upstream product lineage requires further verification.
- API quotas and usage policies require verification.
- Licensing and attribution requirements require review.
- Observed station data integration is not yet implemented.
- Full-city temporal joins have not yet been executed.
- Production database ingestion is not yet implemented.
- Retry, resume, and quarantine policies are currently planned.
- Discovery report selection assumes a complete latest
  discovery run for each city.
- Aggregate coverage metrics must be interpreted together
  with missing and duplicate combination checks.
- Deterministic task identifiers alone do not guarantee
  production idempotency.
- No forecasting accuracy claims have been established.

## 19. Implementation Status

| Component | Status |
|---|---|
| API connectivity discovery | Completed |
| Historical availability discovery | Completed |
| Historical sample quality validation | Completed |
| Multi-city historical discovery | Completed |
| Historical report consolidation | Completed |
| Backfill configuration | Completed |
| Deterministic backfill planner | Completed |
| Planner automated testing | Completed |
| Observed station data discovery | Pending |
| PostgreSQL architecture | Pending |
| Production ingestion pipeline | Pending |
| Full historical backfill | Pending |
| Incremental ingestion | Pending |
| Forecasting models | Pending |

## 20. Conclusion

The historical discovery experiments establish the
availability and structural consistency of the selected
air quality and meteorological samples across ten cities.

A deterministic monthly backfill plan has been generated
for the complete 2024-2025 historical interval.

The next implementation stages will establish the
database architecture, ingestion services, validation
pipeline, and execution mechanisms required to perform
the full historical backfill reliably.

The platform will maintain a clear distinction between
verified discovery results, theoretical workload
estimates, and completed production ingestion.
