
# AirSense BiH — Data Source Discovery

## 1. Purpose

This document records the source discovery, historical availability,
data quality assessment, and source selection decisions for AirSense BiH.

The platform distinguishes modelled air quality concentrations,
meteorological reanalysis, weather forecasts, and observed station
measurements.

## 2. Geographic Coverage

The primary platform covers ten cities in Bosnia and Herzegovina:

- Sarajevo
- Tuzla
- Zenica
- Banja Luka
- Mostar
- Vitez
- Travnik
- Bihać
- Visoko
- Kakanj

Configured city coordinates represent geographic reference points,
not necessarily monitoring station locations.

## 3. Selected Data Sources

| Source | Data type | Role |
|---|---|---|
| Open-Meteo CAMS Europe | Modelled | Primary air quality data |
| Open-Meteo ERA5 | Reanalysis | Historical meteorology |
| Open-Meteo Weather Forecast | Forecast | Future weather features |
| OpenAQ AirNow | Observed | Independent PM2.5 comparison |
| EEA | Observed | Future integration candidate |

Direct EEA historical availability has not been verified.

## 4. Air Quality Variables

- PM2.5
- PM10
- Nitrogen dioxide
- Sulphur dioxide
- Carbon monoxide
- Ozone

## 5. Meteorological Variables

- Temperature
- Relative humidity
- Wind speed
- Wind direction
- Precipitation
- Surface pressure

## 6. API Connectivity Results

The initial connectivity experiment covered ten cities and three
Open-Meteo endpoints.

Results:

- 30 successful city-source combinations
- 3,600 returned source-hour records
- 21,600 valid numeric values
- No missing values in the selected responses
- No duplicate timestamps
- Valid response schemas

These results describe the discovery sample, not continuous
historical availability.

## 7. Historical Availability

The target historical interval is January 1, 2024, through
December 31, 2025, inclusive.

Four sample periods were evaluated:

- January 1–7, 2024
- February 28–March 1, 2024
- July 1–7, 2024
- December 25–31, 2025

Historical CAMS and ERA5 discovery results:

| Metric | Result |
|---|---:|
| City-source-period combinations | 80 |
| Successful combinations | 80 |
| Source-hour records | 11,520 |
| Valid numeric values | 69,120 |
| Missing expected hours | 0 |
| Duplicate timestamps | 0 |
| Invalid numeric values | 0 |

The historical sample covers approximately 3.28% of the planned
two-year interval.

Full historical availability remains unverified until backfill
execution and validation are complete.

## 8. Historical Backfill Plan

| Metric | Planned value |
|---|---:|
| Cities | 10 |
| Historical sources | 2 |
| Calendar months | 24 |
| Monthly ingestion tasks | 480 |
| Hours per city | 17,544 |
| Source-hour records | 350,880 |
| Potential joined city-hour records | 175,440 |
| Potential numeric values | 2,105,280 |

These are planning estimates, not ingested database counts.

## 9. OpenAQ Station Discovery

OpenAQ API v3 authentication and connectivity were verified.

The Bosnia and Herzegovina station discovery returned:

- 31 unique locations
- 29 locations identified as monitors
- 138 unique embedded sensors
- 129 sensors measuring target pollutants
- 13 PM2.5 sensors
- 31 locations with valid coordinates

Embedded sensor metadata does not establish complete historical
measurement availability.

## 10. Selected Observed Sensors

| City | Location ID | Sensor ID | Provider |
|---|---:|---:|---|
| Sarajevo | 9598 | 5077681 | AirNow |
| Banja Luka | 235500 | 1354126 | AirNow |

Both sensors report PM2.5 concentrations in micrograms per cubic
metre and are categorized as government monitors.

The OpenAQ location metadata identifies license ID 33,
US Public Domain, for both selected locations.

OpenAQ license metadata was inspected. Original provider terms
and applicable attribution requirements should be reviewed
before public redistribution.

## 11. Observed Historical Availability

Eight sensor-period combinations were evaluated using the same
four historical periods as the CAMS and ERA5 discovery.

| Metric | Result |
|---|---:|
| Expected hours | 1,152 |
| Returned records | 1,069 |
| Valid measurements | 1,021 |
| Missing hours | 83 |
| Source-flagged measurements | 48 |
| Negative concentrations | 0 |
| Duplicate timestamps | 0 |
| Successful combinations | 7 |
| Quality warning combinations | 1 |
| Failed combinations | 0 |
| Temporal coverage | 92.7951% |
| Valid measurement coverage | 88.6285% |

Source-flagged measurements are conservatively excluded from
the comparison dataset.

Missing observations are not imputed.

## 12. Observed Data Quality Findings

Sensor-level lifetime coverage metadata contained inconsistent
expected counts and percentages exceeding 100%.

The Sarajevo sensor metadata also reported a historical minimum
of -999 micrograms per cubic metre.

The exact provider-specific meaning of this value was not verified.

The platform therefore calculates independent temporal coverage
and validates concentrations rather than relying exclusively on
provider summary statistics.

Quality rules include:

- Explicit UTC timestamp normalization
- Hourly interval validation
- Duplicate timestamp detection
- Parameter and unit validation
- Finite numeric value validation
- Negative concentration rejection
- Source quality flag preservation
- Independent temporal coverage calculation
- Preservation of extreme positive concentrations
- No automatic imputation of observed measurements

## 13. CAMS versus OpenAQ Comparison

Valid observed PM2.5 measurements were matched to CAMS values
using city identity and UTC hour-start timestamps.

| Metric | Sarajevo | Banja Luka | Overall |
|---|---:|---:|---:|
| Matched hours | 524 | 497 | 1,021 |
| MAE | 23.2437 | 32.6815 | 27.8378 |
| RMSE | 33.9331 | 68.9303 | 53.8871 |
| Mean bias | -11.4155 | -30.4340 | -20.6733 |
| Pearson correlation | 0.3102 | 0.5110 | 0.3306 |
| R-squared | -0.7495 | 0.0138 | -0.0687 |
| Observed mean | 37.9676 | 49.6676 | 43.6629 |
| Modelled mean | 26.5521 | 19.2336 | 22.9896 |

Concentration and error metrics are expressed in micrograms
per cubic metre.

Bias is defined as modelled concentration minus observed
concentration.

CAMS underestimated observed PM2.5 concentrations on average
within the evaluated sample.

These results describe exploratory source agreement and are
not machine learning forecasting performance metrics.

## 14. Comparison Limitations

- Only two observed monitoring locations were evaluated.
- Four discontinuous historical periods were selected.
- Station and model grid coordinates are not identical.
- Spatial representativeness differs between sources.
- Temporal aggregation equivalence requires further verification.
- Missing and flagged observations are excluded.
- Results cannot be generalized to all ten cities.
- Modelled concentrations are not equivalent to ground truth.
- Observed measurements may contain measurement uncertainty.

## 15. Architecture Decisions

### Bronze Layer

Preserve original API responses, request metadata, source
identifiers, retrieval timestamps, and source provenance.

### Silver Layer

Normalize timestamps and measurement units, enforce uniqueness,
validate values, and retain quality information.

### Gold Layer

Produce analytical aggregates, forecasting features, pollution
event indicators, and data quality summaries.

Observed and modelled concentrations must remain distinguishable
throughout all processing layers.

## 16. Source Integration Decision

CAMS and ERA5 are selected as primary historical ingestion sources.

Open-Meteo weather forecasts will support future forecasting features.

OpenAQ AirNow measurements are selected for independent exploratory
evaluation at the two verified monitoring locations.

The existing observed discovery scripts remain separate from the
production ingestion pipeline until dedicated integration is implemented.

Direct EEA integration is deferred to a future release.

## 17. Verification

At the end of the discovery implementation:

- 316 automated tests passed.
- Ruff checks passed.
- Historical discovery reports were generated.
- The observed comparison dataset contained 1,021 matched records.

Raw data, generated reports, credentials, and local environment
files are excluded from version control.

## 18. Source References

- Open-Meteo: https://open-meteo.com/
- Air Quality API: https://open-meteo.com/en/docs/air-quality-api
- Historical Weather API: https://open-meteo.com/en/docs/historical-weather-api
- Weather Forecast API: https://open-meteo.com/en/docs
- Copernicus Atmosphere Monitoring Service: https://atmosphere.copernicus.eu/
- OpenAQ: https://openaq.org/
- OpenAQ API documentation: https://docs.openaq.org/
- AirNow: https://www.airnow.gov/
- European Environment Agency: https://www.eea.europa.eu/

Source-specific terms, licensing, and attribution requirements
must be reviewed before public deployment or data redistribution.
