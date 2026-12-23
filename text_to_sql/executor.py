"""Defense-in-depth, read-only, auditable DuckDB SQL executor for Gold marts."""

import hashlib
import time
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import duckdb
import pandas as pd

from text_to_sql.audit import QueryAuditEvent, append_query_audit_event
from text_to_sql.guardrails import DEFAULT_MAX_QUERY_LENGTH, validate_read_only_sql

DEFAULT_GOLD_ALLOWLIST: frozenset[str] = frozenset(
    {
        "mart_labor_kpis_region",
        "main.mart_labor_kpis_region",
        "mart_labor_kpis_demographics",
        "main.mart_labor_kpis_demographics",
        "mart_labor_kpis_age_group",
        "main.mart_labor_kpis_age_group",
        "mart_labor_kpis_annual",
        "main.mart_labor_kpis_annual",
    }
)
DEFAULT_MAX_ROWS = 500
ABSOLUTE_MAX_ROWS = 10000


class SQLGuardrailError(PermissionError):
    """Raised when a SQL query violates read-only or table-allowlist guardrails."""


@dataclass(frozen=True)
class QueryExecutionResult:
    """Structured result returned after a governed read-only SQL execution."""

    query_id: str
    dataframe: pd.DataFrame
    row_count: int
    execution_ms: float
    referenced_tables: tuple[str, ...]


def execute_governed_sql(
    sql: str,
    duckdb_path: Path,
    audit_log_path: Path,
    actor: str = "anonymous",
    allowed_tables: Collection[str] = DEFAULT_GOLD_ALLOWLIST,
    max_rows: int = DEFAULT_MAX_ROWS,
    max_length: int = DEFAULT_MAX_QUERY_LENGTH,
) -> QueryExecutionResult:
    """Validate, execute in sandboxed read-only DuckDB, and audit a Gold-layer SQL query."""
    if not (1 <= max_rows <= ABSOLUTE_MAX_ROWS):
        raise ValueError(f"max_rows must be between 1 and {ABSOLUTE_MAX_ROWS}.")

    query_id = str(uuid4())
    timestamp_utc = datetime.now(timezone.utc).isoformat()
    sql_clean = sql.strip()
    sql_hash = hashlib.sha256(sql.encode("utf-8")).hexdigest()

    validation = validate_read_only_sql(
        sql=sql,
        allowed_tables=allowed_tables,
        max_length=max_length,
    )

    if not validation.is_valid:
        append_query_audit_event(
            audit_log_path,
            QueryAuditEvent(
                query_id=query_id,
                timestamp_utc=timestamp_utc,
                actor=actor,
                decision="DENY",
                sql_sha256=sql_hash,
                sql_text=sql_clean,
                referenced_tables=list(validation.referenced_tables),
                reason=validation.reason,
            ),
        )
        raise SQLGuardrailError(validation.reason or "Query blocked by SQL guardrails.")

    if not duckdb_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {duckdb_path}")

    inner_sql = sql_clean.rstrip(";").strip()
    # Safe because inner_sql has already passed single-statement read-only validation,
    # and max_rows is validated as an integer above.
    bounded_sql = f"SELECT * FROM ({inner_sql}) AS _governed_result LIMIT {int(max_rows)}"  # noqa: S608

    start = time.perf_counter()
    try:
        with duckdb.connect(
            str(duckdb_path),
            read_only=True,
            config={"enable_external_access": False},
        ) as conn:
            df = conn.execute(bounded_sql).fetchdf()
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        append_query_audit_event(
            audit_log_path,
            QueryAuditEvent(
                query_id=query_id,
                timestamp_utc=timestamp_utc,
                actor=actor,
                decision="ERROR",
                sql_sha256=sql_hash,
                sql_text=sql_clean,
                referenced_tables=list(validation.referenced_tables),
                reason=str(exc),
                execution_ms=elapsed_ms,
            ),
        )
        raise

    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    row_count = len(df)

    append_query_audit_event(
        audit_log_path,
        QueryAuditEvent(
            query_id=query_id,
            timestamp_utc=timestamp_utc,
            actor=actor,
            decision="ALLOW",
            sql_sha256=sql_hash,
            sql_text=sql_clean,
            referenced_tables=list(validation.referenced_tables),
            row_count=row_count,
            execution_ms=elapsed_ms,
        ),
    )

    return QueryExecutionResult(
        query_id=query_id,
        dataframe=df,
        row_count=row_count,
        execution_ms=elapsed_ms,
        referenced_tables=validation.referenced_tables,
    )
