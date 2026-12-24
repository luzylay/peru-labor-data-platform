# Peru Labor Data Platform

[![CI](https://github.com/luzylay/peru-labor-data-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/luzylay/peru-labor-data-platform/actions/workflows/ci.yml)
[![Scheduled Pipeline](https://github.com/luzylay/peru-labor-data-platform/actions/workflows/scheduled-pipeline.yml/badge.svg)](https://github.com/luzylay/peru-labor-data-platform/actions/workflows/scheduled-pipeline.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](https://www.python.org/)
[![dbt](https://img.shields.io/badge/dbt-DuckDB%20%2B%20BigQuery-FF694B.svg)](https://www.getdbt.com/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

End-to-end cloud-native, security-first data platform and analytics engineering pipeline for Peru's open labor datasets (**INEI EPEN**), built with **GCP BigQuery**, **DuckDB**, **dbt**, automated security/data quality checks, a live **Google Data Studio** dashboard, and a governed **Text-to-SQL** assistant.

## Live Dashboard (Google Data Studio)

Click the preview below to open the live interactive report connected to **BigQuery Sandbox (`epen_gold`)** (110,447 official non-overlapping INEI 2023-2026 survey records across 11 calendar quarters; the default dashboard view highlights Lima Metropolitana 2026 while the underlying Gold tables hold the full 2023-2026 series and update automatically as new quarters are ingested):

[![Peru Labor Market KPIs Dashboard (INEI EPEN 2026)](docs/assets/dashboard_preview.png)](https://datastudio.google.com/reporting/dd298d5d-d447-422e-b601-d28b2cfcef70)

- **Open Live Report:** [Google Data Studio Dashboard (INEI EPEN 2026, Lima Metropolitana)](https://datastudio.google.com/reporting/dd298d5d-d447-422e-b601-d28b2cfcef70)
- **Gold Data Sources:** `epen_gold.mart_labor_kpis_annual`, `epen_gold.mart_labor_kpis_region`, `epen_gold.mart_labor_kpis_demographics`, and `epen_gold.mart_labor_kpis_age_group`

## How It Works in 30 Seconds

| Pillar | Executive Concept | Technical Implementation | Verified Proof |
| :--- | :--- | :--- | :--- |
| **1. Chain of Custody (Medallion)** | Like a certified evidence vault: raw INEI files are sealed with a digital fingerprint (*Bronze*), cleaned without altering the original (*Silver*), and published under strict schema contracts (*Gold*). | `ingestion/inei_epen_adapter.py`, SHA-256 checksums, JSONL audit logs, dbt `contract: enforced: true`. | 110,447 real 2023-2026 records; **73/73** dbt checks passing (`WARN=0`). |
| **2. Flight Simulator Parity (Dual Engine)** | Like a flight simulator wired identically to the real cockpit: the exact same SQL and quality gates run locally at \$0 cost before deploying to the cloud. | Portable dbt macros running identically on **DuckDB** (local/CI) and **BigQuery Sandbox** (cloud). | Identical **73/73** pass rate on both DuckDB and BigQuery Sandbox. |
| **3. Read-Only Vault Window (Governed AI)** | Like a bank inquiry counter: analysts can ask complex questions over aggregated balances (*Gold*), never touch raw individual rows (*Bronze/Silver*), and every attempt is logged. | `text_to_sql/guardrails.py`, `executor.py` (`read_only=True`, `enable_external_access=False`), `schema_catalog.py`, `audit.py`. | **10/10** automated evals (**100%** adversarial block rate). |

## Verified Quality & Security Gates

| Gate | Tool | Status |
| :--- | :--- | :--- |
| Dependency Vulnerability Scan | `pip-audit` | 0 known CVEs |
| Python Lint & Security Analysis | `ruff` (with Bandit `S` rules) | All checks passed |
| SQL Style & Governance | `SQLFluff` | 0 errors |
| Unit & Integration Tests | `pytest` | 50/50 passed |
| Data Quality & Enforced Contracts | `dbt build` (DuckDB + BigQuery) | 73/73 passed (`WARN=0`) |
| Governed Text-to-SQL Benchmark | `python -m text_to_sql.evals` | 10/10 passed (`100%` adversarial block rate) |

## Overview

Public labor market datasets in Peru (INEI's *Encuesta Permanente de Empleo Nacional*, EPEN) are published as raw, coded microdata files that require rigorous cleaning, expansion-factor weighting, and governance before supporting policy analysis or business intelligence.

This platform implements a reproducible, auditable, zero-billing-friendly data engineering workflow:

1. **Auditable Ingestion (Bronze):** Official INEI EPEN Modulo 76 ZIP/CSV adapter (`ingestion/inei_epen_adapter.py`) and direct Parquet-to-BigQuery Sandbox loader (`ingestion/bq_loader.py`) with SHA-256 cryptographic lineage and append-only JSONL audit trails.
2. **Portable Analytics Engineering (Silver -> Intermediate -> Gold):** Modular dbt models running identically on **DuckDB** (local/CI) and **BigQuery** (cloud) with enforced schema contracts (`int64`, `string`, `numeric`), expansion-factor weighted KPIs, QoQ/YoY deltas, macro-context enrichment, and **73 automated dbt checks**.
3. **DevSecOps & CI/CD (GitHub Actions):** Least-privilege workflows (`permissions: contents: read`) running `pip-audit` (CVE scanning), `ruff` (Bandit `S` security rules), `sqlfluff` (SQL linting), `pytest`, `dbt build`, and scheduled weekly orchestration with 30-day audit artifact retention.
4. **Governed AI Assistant, Analytics & Evals:** One-Page Agent Spec, Pydantic-validated read-only Tool Registry, bounded Agent Runtime with sliding memory and JSONL tracing, Gold-only schema grounding, sandboxed DuckDB execution (`read_only=True`, `enable_external_access=False`), temporal Out-of-Time ML + prescriptive What-If simulation, and an automated **10/10** security & accuracy benchmark (**100% adversarial block rate**).

## Architecture

```mermaid
flowchart LR
    A["INEI EPEN Open Data (ZIP / CSV)"] --> B["Auditable Ingestion (Python + Pydantic + SHA-256)"]
    B --> C["Bronze Layer (Parquet / BigQuery epen_bronze)"]
    C --> D["Silver Layer (dbt stg_epen_empleo + PII-free)"]
    D --> E["Intermediate Layer (dbt int_epen_pea_enriched)"]
    E --> F["Gold Layer (dbt Marts + Enforced Contracts)"]
    F --> G["BI Dashboard (Google Data Studio)"]
    F --> H["Governed Text-to-SQL (Read-Only Sandbox + Evals + Audit Log)"]
```

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| Language & Validation | Python 3.11+, Pydantic, Pandas, PyArrow |
| Data Warehouse & Local Dev | Google Cloud BigQuery (Sandbox), DuckDB, Parquet |
| Transformation & Data Quality | dbt (`dbt-bigquery` / `dbt-duckdb`), Enforced Contracts, SQLFluff |
| Security & Auditability | SHA-256 Lineage, Append-Only JSONL Audit Logs, `pip-audit`, Ruff (Bandit `S`), Non-Root Docker |
| Infrastructure as Code | OpenTofu / Terraform (`infra/gcp/`) with Least-Privilege IAM |
| BI & Governed AI Layer | Google Data Studio, Read-Only SQL Guardrails, Gold Schema Grounding, Automated Evals |
| CI/CD & Orchestration | GitHub Actions (`ci.yml`, `scheduled-pipeline.yml`), Pytest |

## Repository Structure

```text
peru-labor-data-platform/
|-- .github/
|   `-- workflows/
|       |-- ci.yml                     # Security audit, lint, tests, dbt build & Text-to-SQL evals
|       `-- scheduled-pipeline.yml     # Weekly scheduled Medallion run + 30-day audit artifacts
|-- analytics/
|   |-- generate_insights_chart.py     # Auditable read-only Gold chart generator (SHA-256 logged)
|   |-- labor_ml.py                    # Temporal Out-of-Time informality ML model (zero pickle)
|   `-- prescriptive_simulator.py      # Gold-only What-If formalization impact simulator
|-- dbt_project/
|   |-- macros/                        # Portable DuckDB/BigQuery types & schema routing
|   |-- models/
|   |   |-- staging/                   # Silver: stg_epen_empleo + Bronze source lineage tests
|   |   |-- intermediate/              # Intermediate: int_epen_pea_enriched (ephemeral)
|   |   `-- marts/                     # Gold: annual, region, demographics & age_group KPI marts
|   |-- seeds/                         # Macroeconomic context seed (peru_macro_context.csv)
|   |-- tests/                         # Singular grain-uniqueness & KPI range tests
|   |-- dbt_project.yml
|   `-- profiles.example.yml
|-- docs/
|   |-- agent_spec.md                  # One-Page Agent Specification (limits, HITL, tracing)
|   |-- architecture.md                # Architecture Decision Records (ADR-001 to ADR-003)
|   `-- business_analytics_framework.md # 4 Maturity Levels, KPI Tree, 5 V's, RACI, 6-Slide Script & MLOps
|-- infra/
|   `-- gcp/                           # OpenTofu/Terraform least-privilege GCP blueprint
|-- ingestion/
|   |-- audit.py                       # SHA-256 hashing & append-only JSONL audit logger
|   |-- bq_loader.py                   # Direct Parquet-to-BigQuery Sandbox loader (no GCS required)
|   |-- config.py                      # Fail-fast Pydantic settings
|   |-- epen_loader.py                 # Auditable CSV-to-Parquet Bronze loader
|   |-- inei_epen_adapter.py           # Official INEI EPEN Modulo 76 ZIP/CSV mapper
|   `-- sample_data.py                 # Deterministic PII-free synthetic dataset for CI
|-- text_to_sql/
|   |-- agent_runtime.py               # Bounded multi-step runtime, sliding memory & JSONL tracing
|   |-- audit.py                       # Append-only JSONL query audit trail
|   |-- evals.py                       # Automated benign + adversarial security benchmark
|   |-- executor.py                    # Sandboxed read-only DuckDB executor (Gold allowlist)
|   |-- guardrails.py                  # Defense-in-depth SQL validator
|   |-- schema_catalog.py              # Gold-only schema grounding catalog
|   `-- tools.py                       # Pydantic-validated read-only Tool Registry
|-- tests/                             # 50 automated unit & security tests
|-- .dockerignore
|-- .env.example
|-- .sqlfluff
|-- Dockerfile                         # Hardened non-root container image
|-- pyproject.toml
|-- SECURITY.md                        # Threat model, active mitigations & repo hardening checklist
`-- README.md
```

## Roadmap Status

- [x] **Phase 1: Foundation, Security & Auditable Ingestion.** CI pipeline, SHA-256 lineage, JSONL audit logging, Zip-Slip/Zip-Bomb guards, fail-fast config, Bandit (`S`) rules, and official INEI EPEN adapter.
- [x] **Phase 2: Analytics Engineering (dbt).** Portable Silver, Intermediate, and Gold models (annual, region, demographics, age_group) with enforced contracts, macro-context seed, SQLFluff linting, and **73/73** passing dbt checks across DuckDB and BigQuery.
- [x] **Phase 3: Cloud Deployment, Orchestration & BI.** Live BigQuery Sandbox deployment (**110,447** real non-overlapping 2023-2026 INEI records across 11 calendar quarters), live Google Data Studio dashboard, non-root Dockerfile, scheduled GitHub Actions orchestration, and OpenTofu/Terraform GCP IaC blueprint.
- [x] **Phase 4: Governed AI Assistant, 4-Level Analytics & Evals.** One-Page Agent Spec, Pydantic Tool Registry, bounded Agent Runtime with anti-context-rot memory and JSONL tracing, Gold-only schema grounding, sandboxed read-only executor, temporal ML (`analytics/labor_ml.py`), prescriptive What-If simulator (`analytics/prescriptive_simulator.py`), and **10/10** automated security evals in CI.

## Quickstart (Local Development, \$0 Cost)

1. Clone the repository and create a virtual environment:

```bash
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate
```

2. Install dependencies (local development with DuckDB, dbt, SQLFluff, and `pip-audit`):

```bash
pip install -e ".[dev,local]"
```

3. Copy the environment and dbt profile templates:

```bash
cp .env.example .env
cp dbt_project/profiles.example.yml dbt_project/profiles.yml
```

4. Run security audits, linting, tests, the local Medallion pipeline, and Text-to-SQL evals:

```bash
pip-audit --skip-editable
ruff check .
sqlfluff lint dbt_project/models dbt_project/tests
pytest -v
python -m ingestion.sample_data
dbt build --project-dir dbt_project --profiles-dir dbt_project --no-send-anonymous-usage-stats
python -m text_to_sql.evals
```

5. Optional containerized execution (non-root Docker image):

```bash
docker build -t peru-labor-data-platform:local .
docker run --rm peru-labor-data-platform:local
```

6. Optional GCP BigQuery Sandbox / Cloud deployment:
   - Load Bronze Parquet directly to BigQuery Sandbox: `python -m ingestion.bq_loader`
   - Run dbt against BigQuery Sandbox: `dbt build --target bigquery_sandbox --project-dir dbt_project --profiles-dir dbt_project`
   - Full IaC blueprint: see [infra/gcp/README.md](infra/gcp/README.md) (OpenTofu / Terraform with least-privilege IAM).

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
