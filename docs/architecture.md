# Architecture Decision Records (ADRs)

## ADR-001: Medallion Architecture with BigQuery, dbt, and Governed Text-to-SQL

- **Date:** 2026-12-20
- **Status:** Accepted

### Context

Open labor datasets in Peru (INEI EPEN) are distributed as raw CSV/SPSS files with coded categorical variables and periodic schema shifts. Analysts and decision-makers need reliable, documented tables rather than ad-hoc notebooks.

### Decision

1. **Medallion Layering:** Separate raw ingested records (`Bronze`), cleaned and standardized entities (`Silver`), and aggregated business/policy metrics (`Gold`).
2. **Dual Execution Mode:** Support local development using Parquet + DuckDB so contributors can run pipelines and tests without cloud billing, while targeting Google Cloud Storage + BigQuery for production deployment.
3. **Analytics Engineering with dbt:** Encapsulate all SQL transformations, documentation, and data quality assertions (`not_null`, `unique`, `accepted_values`) in version-controlled dbt models.
4. **Governed Text-to-SQL:** Restrict natural language querying strictly to Gold mart views and enforce programmatic read-only SQL guardrails before any query execution.

### Consequences

- Higher initial setup discipline compared to standalone notebooks.
- Strong reproducibility, testability, and cloud portability suitable for enterprise analytics and public-sector regulatory reporting.
