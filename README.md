
# AirSense BiH

**Environmental Intelligence & Air Quality Analytics Platform**

AirSense BiH is an end-to-end data engineering, environmental
analytics, and machine learning project focused on air quality
across Bosnia and Herzegovina.

## Project Status

Under active development.

The current phase focuses on project initialization,
data source discovery, and data availability assessment.

## Objectives

- Collect air quality and meteorological data from public APIs.
- Build a reliable Bronze, Silver, and Gold data architecture.
- Automate historical backfills and incremental data ingestion.
- Validate, standardize, and monitor environmental data.
- Analyze historical pollution patterns and meteorological factors.
- Evaluate time-series models for PM2.5 forecasting.
- Detect potential pollution events and data quality anomalies.
- Provide an interactive environmental intelligence platform.


## Geographic Coverage

AirSense BiH covers ten cities across Bosnia and Herzegovina:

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

The selected cities represent diverse urban, industrial,
and geographic environments, enabling comparative analysis
of air pollution patterns and meteorological conditions.

City coordinates represent geographic reference locations,
not physical air quality monitoring stations.

## Candidate Data Sources

- Open-Meteo Air Quality API
- Open-Meteo Weather API
- OpenAQ
- European Environment Agency (EEA)

Source availability, coverage, licensing, and data quality
will be evaluated before production ingestion.

## Data Transparency

Modelled air quality estimates and station-based observations
will be stored and identified separately.

AirSense BiH is an educational and research-oriented portfolio
project. It is not an official environmental monitoring service.

## Development Environment

- Python 3.11
- Git
- Docker
- Visual Studio Code

## License

Project licensing and third-party data attribution will be
documented before the public release.


## Data Source Validation

The initial source discovery phase has been completed.

| Validation metric | Result |
|---|---:|
| Configured cities | 10 |
| Successful Open-Meteo connectivity checks | 30 |
| Successful historical discovery combinations | 80 |
| Valid historical CAMS and ERA5 values | 69,120 |
| Discovered OpenAQ locations | 31 |
| Discovered OpenAQ sensors | 138 |
| Valid observed PM2.5 measurements | 1,021 |
| Matched modelled-observed measurements | 1,021 |
| Observed valid measurement coverage | 88.63% |
| Automated tests passed | 316 |

The exploratory comparison identified systematic CAMS
underestimation within the selected station-period sample.

Modelled and observed concentrations are treated as distinct
data products throughout the platform.

For detailed methodology, results, and limitations, see
[Data Source Discovery](docs/source_discovery.md).

For the planned historical ingestion strategy, see
[Historical Backfill Strategy](docs/historical_backfill_strategy.md).

