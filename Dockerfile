FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    AIRSENSE_PROJECT_ROOT=/app \
    TZ=UTC \
    OMP_NUM_THREADS=2 \
    OPENBLAS_NUM_THREADS=2 \
    MKL_NUM_THREADS=2 \
    PREFECT_SERVER_ANALYTICS_ENABLED=false \
    PREFECT_SERVER_EPHEMERAL_STARTUP_TIMEOUT_SECONDS=120 \
    DO_NOT_TRACK=1

WORKDIR /app
ENV PYTHONPATH=/app:/app/src

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml constraints.txt README.md ./

RUN python -c "import tomllib; from pathlib import Path; config = tomllib.loads(Path('pyproject.toml').read_text()); Path('/tmp/requirements.txt').write_text('\n'.join(config['project']['dependencies']))" \
    && python -m pip install -c constraints.txt -r /tmp/requirements.txt

COPY src/ ./src/

RUN python -m pip install --no-deps .

COPY configs/ ./configs/
COPY scripts/ ./scripts/
COPY frontend/ ./frontend/
COPY alembic/ ./alembic/
COPY alembic.ini ./
COPY .streamlit/ ./.streamlit/

RUN mkdir -p artifacts data \
    && useradd --create-home --uid 10001 airsense \
    && chown -R airsense:airsense /app

USER airsense

EXPOSE 8000 8501

CMD ["uvicorn", "airsense.api.main:app", "--host", "0.0.0.0", "--port", "8000"]