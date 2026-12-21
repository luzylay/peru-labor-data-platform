# Hardened, non-root container image for auditable Bronze -> Silver -> Gold pipeline execution
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ENVIRONMENT=local \
    RAW_DATA_DIR=data/raw \
    PROCESSED_DATA_DIR=data/processed \
    AUDIT_LOG_DIR=logs/audit

WORKDIR /app

# Create a dedicated unprivileged user (least privilege)
RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser

# Copy package metadata and source code
COPY pyproject.toml README.md ./
COPY ingestion ./ingestion
COPY text_to_sql ./text_to_sql
COPY dbt_project ./dbt_project

# Upgrade pip and setuptools to mitigate known CVEs and install runtime + local dbt-duckdb
RUN python -m pip install --upgrade pip setuptools \
    && pip install --no-cache-dir ".[local]" \
    && cp dbt_project/profiles.example.yml dbt_project/profiles.yml \
    && mkdir -p data/raw data/processed logs/audit \
    && chown -R appuser:appgroup /app

USER appuser

# Default command runs auditable Bronze ingestion followed by dbt build (0 telemetry)
CMD ["sh", "-c", "python -m ingestion.sample_data && dbt build --project-dir dbt_project --profiles-dir dbt_project --no-send-anonymous-usage-stats"]
