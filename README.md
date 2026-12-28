# AirSense BiH

### Environmental Intelligence & Air Quality Analytics Platform

An end-to-end data engineering and machine learning platform for
environmental monitoring, historical air quality analytics, PM2.5
forecasting, and anomaly detection across Bosnia and Herzegovina.

![Python](https://img.shields.io/badge/Python-3.11-3776AB)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1)
![Prefect](https://img.shields.io/badge/Orchestration-Prefect-024DFD)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-FF4B4B)
![XGBoost](https://img.shields.io/badge/ML-XGBoost-228B22)
![Docker](https://img.shields.io/badge/Containerization-Docker-2496ED)

## Project Overview

AirSense BiH transforms heterogeneous environmental data into a
structured analytical platform combining data engineering, machine
learning, explainable AI, backend development, and interactive
visualization.

The platform covers ten cities in Bosnia and Herzegovina:

Sarajevo, Tuzla, Zenica, Banja Luka, Mostar, Vitez, Travnik,
Bihać, Visoko, and Kakanj.

The project addresses four main questions:

- How does air quality vary across cities, seasons, and weather conditions?
- Can historical environmental patterns predict PM2.5 concentrations
  24 hours ahead?
- Which environmental observations exhibit unusual behavior?
- How can environmental pipelines remain reproducible, observable,
  and resilient to ingestion failures?

## Key Results

| Metric | Result |
|---|---:|
| Cities covered | 10 |
| Historical period | 2024–2025 |
| Historical days | 731 |
| Joined hourly environmental records | 175,440 |
| Air quality and weather source-hour records | 350,880 |
| Historical hourly coverage | 100% |
| Monthly ingestion chunks | 480 |
| Forecasting features | 47 |
| Forecasting horizon | 24 hours |
| Held-out forecasting predictions | 43,920 |
| Matched observed/modelled PM2.5 records | 1,021 |
| Anomaly evaluation records | 87,600 |
| Automated tests | 538+ |

Historical coverage refers to the completed modelled air quality
and weather dataset, not physical monitoring station coverage.

## System Architecture

```mermaid
flowchart TD
    A[Open-Meteo CAMS Air Quality] --> D[Data Ingestion]
    B[Open-Meteo ERA5 Weather] --> D
    C[OpenAQ Station Observations] --> E[Observed Data Import]

    D --> F[Prefect Orchestration]
    F --> G[Bronze Raw Responses]
    E --> G

    G --> H[Validation and Transformation]
    H --> I[Silver Standardized Data]
    I --> J[Gold Analytical Views]

    J --> K[Feature Engineering]
    K --> L[Forecasting Models]
    K --> M[Anomaly Detection]
    L --> N[SHAP Explainability]

    J --> O[FastAPI]
    L --> O
    M --> O
    N --> O

    F --> P[Pipeline Monitoring]
    P --> O

    O --> Q[Streamlit Dashboard]
```

## Data Sources

| Source | Data Type | Purpose |
|---|---|---|
| Open-Meteo CAMS Europe | Modelled | Hourly air pollutant concentrations |
| Open-Meteo ERA5 | Reanalysis | Historical meteorological variables |
| OpenAQ | Observed | Exploratory comparison with station measurements |

Air quality variables include PM2.5, PM10, nitrogen dioxide,
sulphur dioxide, carbon monoxide, and ozone.

Meteorological variables include temperature, relative humidity,
wind speed, wind direction, precipitation, and surface pressure.

All timestamps are standardized to UTC.

Modelled concentrations and physical station observations are
treated as distinct data products.

## Data Engineering

### Medallion Architecture

The PostgreSQL database separates ingestion, standardized data,
analytics, reference data, and operational monitoring.

| Layer | Responsibility |
|---|---|
| Bronze | Raw JSON responses, request metadata, payload hashes |
| Silver | Validated and standardized hourly environmental records |
| Gold | Analytical views and aggregated environmental statistics |
| Reference | City metadata and source definitions |
| Monitoring | Pipeline execution status and ingestion statistics |

### Pipeline Reliability

- Prefect-based workflow orchestration
- Monthly historical ingestion chunks
- Resumable historical backfill
- Incremental missing-date detection
- HTTP retries and exponential backoff
- Request fingerprinting and payload hashing
- Idempotent database upserts
- UTC timestamp validation
- Schema, unit, and physical-range validation
- Pipeline execution logging
- Alembic database migrations

The historical ingestion process recovered from interrupted
network requests without duplicating standardized hourly records.

## Machine Learning

### PM2.5 Forecasting

The forecasting task predicts modelled PM2.5 concentration at
a single target timestamp 24 hours after the forecast origin.

The feature engineering pipeline includes:

- Historical pollutant concentrations
- Meteorological variables
- Lagged pollutant measurements
- Rolling means and standard deviations
- Cyclical temporal features
- Cyclical wind direction features
- City-level categorical information

The model uses information available at or before the forecast
origin. Future realized weather observations are not included.

### Evaluation Strategy

- Chronological training, validation, and test partitions
- Purging of samples whose targets cross partition boundaries
- Expanding-window backtesting
- Comparison against persistence and weekly seasonal baselines
- Model selection based on validation MAE
- Final evaluation on July–December 2025

### Validation Results

| Model | MAE | RMSE | R² |
|---|---:|---:|---:|
| Persistence | 7.8376 | 13.4753 | 0.5761 |
| Weekly Seasonal Naive | 12.9238 | 22.1059 | -0.1406 |
| Linear Regression | 7.2619 | 11.7401 | 0.6783 |
| Random Forest | 7.2289 | 12.0128 | 0.6632 |
| XGBoost | **7.0453** | 11.9961 | 0.6641 |

XGBoost was selected because it achieved the lowest validation MAE.

### Held-Out Test Results

| Model | MAE | RMSE | R² |
|---|---:|---:|---:|
| Persistence | 6.7298 | **11.8741** | **0.6654** |
| Weekly Seasonal Naive | 9.6699 | 16.5061 | 0.3535 |
| XGBoost | **6.4212** | 11.9639 | 0.6603 |

MAE and RMSE are expressed in micrograms per cubic meter.

XGBoost achieved a 4.59% reduction in test MAE relative to
the persistence baseline.

The improvement is modest. Persistence remained slightly better
in test RMSE and R², demonstrating the importance of evaluating
machine learning models against strong baselines.

### Explainable AI

SHAP is used to analyze the contribution of forecasting features
and provide insight into model behavior.

Feature importance is exposed through the API and dashboard.

SHAP explanations describe model behavior and should not be
interpreted as evidence of causal relationships.

### Anomaly Detection

The platform combines two complementary approaches:

- Past-only rolling statistical anomaly detection
- City-specific Isolation Forest models

Isolation Forest models are fitted on 2024 data and evaluated
on 2025 data.

| Metric | Result |
|---|---:|
| Evaluated city-hours | 87,600 |
| Combined anomaly candidates | 4,154 |
| Candidate rate | 4.74% |

Detected anomalies represent unusual environmental patterns,
not independently verified pollution incidents.

## Observed vs. Modelled Air Quality

An exploratory comparison was conducted using OpenAQ PM2.5
observations from Sarajevo and Banja Luka.

| Metric | Result |
|---|---:|
| Matched valid observations | 1,021 |
| MAE | 27.8378 |
| RMSE | 53.8871 |
| Mean bias (modelled minus observed) | -20.6733 |
| Pearson correlation | 0.3306 |

The comparison highlights differences between gridded atmospheric
model outputs and local station measurements.

These results are source-agreement metrics, not forecasting
model performance metrics.

## Interactive Dashboard

The Streamlit environmental observatory provides six modules:

| Module | Functionality |
|---|---|
| Overview | Environmental indicators and city-level summaries |
| City Explorer | Detailed city-specific environmental analysis |
| Analytics | Historical trends and cross-city comparisons |
| Forecasts | PM2.5 predictions, evaluation, and explainability |
| Anomalies | Statistical and machine learning anomaly candidates |
| Data Health | Pipeline monitoring and data quality indicators |

### Dashboard Preview

#### Environmental Overview

![Overview](docs/screenshots/overview%20%282%29.png)

#### City Explorer

![City Explorer](docs/screenshots/city-explorer.png)

#### Historical Analytics

![Analytics](docs/screenshots/analytics.png)

#### PM2.5 Forecasting

![Forecasts](docs/screenshots/forecasts.png)

#### Anomaly Detection

![Anomalies](docs/screenshots/anomalies.png)

#### Pipeline Monitoring

![Data Health](docs/screenshots/data-health.png)

## API

FastAPI provides access to analytical data, forecasting results,
model evaluation, anomaly candidates, and operational monitoring.

| Endpoint | Description |
|---|---|
| `/health` | Application health |
| `/ready` | Application readiness |
| `/api/v1/cities` | Supported cities |
| `/api/v1/cities/{city_id}/forecast` | PM2.5 forecast |
| `/api/v1/cities/{city_id}/anomalies` | Anomaly records |
| `/api/v1/models/metrics` | Forecasting evaluation |
| `/api/v1/models/explainability` | Model explanations |
| `/api/v1/models/anomaly-summary` | Anomaly statistics |
| `/api/v1/pipeline/runs` | Pipeline execution history |

Interactive API documentation is available through Swagger UI.

## Technology Stack

| Area | Technologies |
|---|---|
| Programming | Python 3.11 |
| Database | PostgreSQL 16, SQLAlchemy, Psycopg |
| Migrations | Alembic |
| Orchestration | Prefect |
| Data Processing | Pandas, NumPy |
| Machine Learning | Scikit-learn, XGBoost |
| Explainability | SHAP |
| Backend | FastAPI, Pydantic, Uvicorn |
| Frontend | Streamlit, Plotly, PyDeck |
| Testing | Pytest |
| Code Quality | Ruff |
| Infrastructure | Docker, Docker Compose |
| Continuous Integration | GitHub Actions |

## Project Structure

```text
airsense-bih/
├── .github/
│   └── workflows/
├── .streamlit/
├── alembic/
├── configs/
├── docs/
├── frontend/
│   └── views/
├── scripts/
├── src/
│   └── airsense/
│       ├── analytics/
│       ├── api/
│       ├── core/
│       ├── db/
│       ├── ingestion/
│       ├── ml/
│       ├── monitoring/
│       ├── orchestration/
│       └── transformation/
├── tests/
├── artifacts/             # Generated locally
├── data/                  # Generated locally
├── compose.yaml
├── compose.dev.yaml
├── constraints.txt
├── Dockerfile
├── pyproject.toml
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.11
- Docker Desktop with Docker Compose
- Git
- Sufficient disk space for containers, historical data, and models
- Internet access for initial data ingestion

### 1. Configure the Environment

Clone the repository and navigate to the project directory.

On Windows PowerShell:

```powershell
Copy-Item .env.example .env

python -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install -c constraints.txt -e ".[dev]"
```

Configure database credentials in `.env`.

An OpenAQ API key is required only for optional observed-data
collection.

### 2. Initialize PostgreSQL

```bash
docker compose up -d postgres

alembic upgrade head

python -m scripts.seed_database
```

### 3. Populate Historical Data

```bash
python -m scripts.run_backfill --start-date 2024-01-01 --end-date 2025-12-31
```

Historical ingestion performs external API requests and may take
considerable time depending on network conditions and rate limits.

Completed ingestion chunks can be reused when resuming a backfill.

### 4. Generate Machine Learning Artifacts

```bash
python -m scripts.prepare_ml_dataset

python -m scripts.train_models

python -m scripts.detect_anomalies

python -m scripts.explain_model
```

Historical datasets and trained model artifacts are generated
locally and are not committed to version control.

### 5. Start the Application

```bash
docker compose up -d --build
```

| Service | URL |
|---|---|
| Streamlit Dashboard | http://localhost:8501 |
| FastAPI | http://localhost:8000 |
| Swagger UI | http://localhost:8000/docs |

For development with an existing application image:

```bash
docker compose -f compose.yaml -f compose.dev.yaml up -d --no-build
```

### 6. Incremental Ingestion

Preview missing historical chunks without downloading new data:

```bash
python -m scripts.run_incremental --city sarajevo --start-date 2024-01-01 --end-date 2024-01-31 --dry-run
```

## Testing and Continuous Integration

```bash
ruff check .

pytest -q -W error
```

The GitHub Actions workflow is configured to verify:

- Code quality and formatting
- Database migrations
- Reference data initialization
- Automated tests
- Docker image builds
- Application imports

The ML dependency constraints preserve the verified versions
of key numerical and machine learning libraries.

## Limitations

- CAMS data represents gridded atmospheric model estimates,
  not direct street-level measurements.
- ERA5 weather data is retrospective reanalysis.
- Forecasting targets modelled PM2.5 rather than station-level
  observed PM2.5.
- Forecasts are historical-origin predictions, not an operational
  real-time forecasting service.
- The forecasting horizon represents one target timestamp,
  not a complete 24-hour trajectory.
- Observed-data comparison covers selected historical periods
  and two cities.
- Anomaly candidates are not independently verified incidents.
- Incremental ingestion is implemented but not deployed as
  an always-running production schedule.
- The project is designed as a local analytical platform
  and portfolio demonstration.

## Data Attribution

- [Open-Meteo Air Quality API](https://open-meteo.com/en/docs/air-quality-api)
- [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [Copernicus Atmosphere Monitoring Service](https://atmosphere.copernicus.eu/)
- [Copernicus Climate Data Store](https://cds.climate.copernicus.eu/)
- [OpenAQ](https://openaq.org/)

External environmental data remains subject to the respective
providers' attribution and usage requirements.

## Author

**Irma**

Portfolio project focused on Data Engineering, Machine Learning,
Explainable AI, and end-to-end analytical system development.