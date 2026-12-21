# Peru Labor Data Platform

End-to-end cloud-native data platform and analytics engineering pipeline for Peru's open labor and regulatory datasets (INEI EPEN), built with GCP BigQuery, dbt, automated data quality checks, and a governed Text-to-SQL AI assistant.

## Overview

Public labor market datasets in Peru (such as INEI's Encuesta Permanente de Empleo Nacional - EPEN) are published as raw, fragmented files that require significant cleaning before they can support policy analysis, workforce research, or business intelligence.

This platform solves that problem by implementing a reproducible, production-oriented data engineering workflow:

1. Automated ingestion and schema validation into a Bronze layer (local Parquet/DuckDB for development, Google Cloud Storage / BigQuery for production).
2. Modular SQL transformations and data quality testing with dbt across Staging (Silver) and Marts (Gold) layers.
3. Continuous Integration (GitHub Actions) for Python linting, unit tests, and SQL governance.
4. A governed, read-only Text-to-SQL assistant that enables natural language querying over curated Gold marts with strict SQL safety guardrails and evaluation metrics.

## Architecture

```mermaid
flowchart LR
    A["Open Data Sources (INEI EPEN / Public APIs)"] --> B["Ingestion Layer (Python + Pydantic)"]
    B --> C["Bronze Layer (GCS / Raw BigQuery)"]
    C --> D["Silver Layer (dbt Staging & Cleaning)"]
    D --> E["Gold Layer (dbt Marts & KPIs)"]
    E --> F["BI Dashboards (Looker Studio / Power BI)"]
    E --> G["Governed Text-to-SQL Assistant (Read-Only Guardrails + Evals)"]
```

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| Language & Validation | Python 3.11+, Pydantic, Pandas, PyArrow |
| Data Warehouse & Local Dev | Google Cloud BigQuery, GCS, DuckDB |
| Transformation & Data Quality | dbt (dbt-bigquery / dbt-duckdb), SQL |
| Governed AI Layer | Read-only SQL Guardrails, Text-to-SQL Evaluation Suite |
| CI/CD & Quality | GitHub Actions, Pytest, Ruff |

## Repository Structure

```text
peru-labor-data-platform/
|-- .github/
|   `-- workflows/
|       `-- ci.yml                # Lint and unit test pipeline
|-- data/
|   |-- raw/                      # Local raw files (gitignored)
|   `-- processed/                # Local processed Parquet files (gitignored)
|-- dbt_project/
|   |-- models/
|   |   |-- staging/              # Silver layer: cleaned, typed models
|   |   |-- intermediate/         # Reusable business logic
|   |   `-- marts/                # Gold layer: analytics-ready tables
|   |-- dbt_project.yml
|   `-- profiles.example.yml
|-- docs/
|   `-- architecture.md           # Architecture Decision Records (ADRs)
|-- ingestion/
|   |-- config.py                 # Environment and GCP configuration
|   `-- epen_loader.py            # INEI EPEN ingestion and validation
|-- text_to_sql/
|   `-- guardrails.py             # Read-only SQL validator and safety checks
|-- tests/
|   `-- test_guardrails.py        # Unit tests for SQL safety guardrails
|-- .env.example
|-- pyproject.toml
`-- README.md
```

## Roadmap

- **Phase 1 - Foundation & Ingestion:** Repository setup, CI pipeline, SQL safety guardrails, and INEI EPEN Bronze ingestion script.
- **Phase 2 - Analytics Engineering (dbt):** Staging, intermediate, and mart models with automated dbt schema tests (`not_null`, `unique`, `accepted_values`).
- **Phase 3 - Cloud Deployment & Orchestration:** BigQuery deployment, scheduled ingestion runs, and Looker Studio / Power BI semantic layer.
- **Phase 4 - Governed Text-to-SQL & Evals:** Natural language to BigQuery SQL interface with read-only enforcement, schema grounding, and an automated evaluation benchmark.

## Quickstart (Local Development)

1. Clone the repository and create a virtual environment:

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

2. Install dependencies (local development with DuckDB, dbt, SQLFluff, and pip-audit):

```bash
pip install -e ".[dev,local]"
```

3. Copy the environment and dbt profile templates:

```bash
cp .env.example .env
cp dbt_project/profiles.example.yml dbt_project/profiles.yml
```

4. Run security audits, linting, tests, and the full local Medallion pipeline (\$0 cost):

```bash
pip-audit --skip-editable
ruff check .
sqlfluff lint dbt_project/models dbt_project/tests
pytest -v
python -m ingestion.sample_data
dbt build --project-dir dbt_project --profiles-dir dbt_project --no-send-anonymous-usage-stats
```

5. Optional containerized execution (non-root Docker image):

```bash
docker build -t peru-labor-data-platform:local .
docker run --rm peru-labor-data-platform:local
```

6. Optional GCP deployment blueprint: see [infra/gcp/README.md](infra/gcp/README.md) (OpenTofu / Terraform with least-privilege IAM).

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
