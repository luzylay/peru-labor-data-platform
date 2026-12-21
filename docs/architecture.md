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

---

## ADR-002: Security, Governance, and Auditability Controls

- **Date:** 2026-12-20
- **Status:** Accepted

### Context

Because the platform ingests official public labor statistics and exposes an AI-assisted Text-to-SQL interface, every data transformation and query execution must be tamper-evident, least-privilege, and traceable end-to-end.

### Decision

1. **Cryptographic Data Lineage (Ingestion):** Every Bronze Parquet file embeds `_ingestion_run_id`, `_ingested_at_utc`, `_source_file`, and `_source_sha256`, and writes an immutable JSONL audit record with both source and output SHA-256 digests, row/column counts, and execution status (`SUCCESS` / `FAILED`).
2. **Path Traversal & Config Fail-Fast:** Ingestion supports base-directory containment checks and `Settings` fails fast when `ENVIRONMENT=gcp` is missing real cloud identifiers.
3. **Defense-in-Depth Text-to-SQL Guardrails:** Candidate SQL queries are restricted to single `SELECT`/`WITH` statements, bounded in length, blocked from DDL/DML/system/file-access operations (`COPY`, `ATTACH`, `PRAGMA`, `read_parquet`, `getenv`, etc.), and optionally constrained to an explicit Gold-layer table allowlist.
4. **Immutable Query Audit Trail:** Every Text-to-SQL validation attempt (`ALLOW` or `DENY`) is recorded in an append-only JSONL log with `query_id`, UTC timestamp, actor, SQL SHA-256 hash, referenced tables, and denial reason.
5. **CI Security Baseline:** GitHub Actions runs with `permissions: contents: read` (least privilege) and enforces Ruff Bandit (`S`) security lint rules alongside unit tests.

### Consequences

- Any Bronze record or AI-generated query can be audited back to its exact input file hash or actor/timestamp.
- Additional guardrail rules may require updating the allowlist when new Gold marts are added.
