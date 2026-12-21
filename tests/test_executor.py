"""Integration and security tests for the governed read-only DuckDB executor."""

import json
from pathlib import Path

import duckdb
import pytest

from text_to_sql.executor import SQLGuardrailError, execute_governed_sql


def _create_test_duckdb(db_path: Path) -> Path:
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE mart_labor_kpis_region (
                survey_year INTEGER,
                region_name VARCHAR,
                informality_rate_pct DOUBLE,
                avg_monthly_income_pen DOUBLE
            );
            INSERT INTO mart_labor_kpis_region VALUES
                (2025, 'Lima', 33.33, 2600.0),
                (2025, 'Arequipa', 66.67, 1850.0),
                (2025, 'Cusco', 50.00, 1790.0);
            CREATE TABLE stg_epen_empleo (
                record_id VARCHAR,
                region_name VARCHAR
            );
            INSERT INTO stg_epen_empleo VALUES ('R1', 'Lima');
            """
        )
    return db_path


def test_execute_governed_sql_allows_gold_query_and_enforces_max_rows(tmp_path: Path) -> None:
    db_path = _create_test_duckdb(tmp_path / "test.duckdb")
    audit_log = tmp_path / "audit_queries.jsonl"

    result = execute_governed_sql(
        sql=(
            "SELECT region_name, avg_monthly_income_pen "
            "FROM mart_labor_kpis_region ORDER BY 2 DESC;"
        ),
        duckdb_path=db_path,
        audit_log_path=audit_log,
        actor="policy-analyst@peru.gov.pe",
        max_rows=2,
    )

    assert result.row_count == 2
    assert list(result.dataframe["region_name"]) == ["Lima", "Arequipa"]
    assert result.referenced_tables == ("mart_labor_kpis_region",)

    events = [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines()]
    assert len(events) == 1
    assert events[0]["decision"] == "ALLOW"
    assert events[0]["actor"] == "policy-analyst@peru.gov.pe"
    assert events[0]["row_count"] == 2
    assert events[0]["execution_ms"] >= 0


def test_execute_governed_sql_blocks_silver_table_and_audits_deny(tmp_path: Path) -> None:
    db_path = _create_test_duckdb(tmp_path / "test.duckdb")
    audit_log = tmp_path / "audit_queries.jsonl"

    with pytest.raises(SQLGuardrailError, match="stg_epen_empleo"):
        execute_governed_sql(
            sql="SELECT * FROM stg_epen_empleo;",
            duckdb_path=db_path,
            audit_log_path=audit_log,
            actor="untrusted-agent",
        )

    events = [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines()]
    assert len(events) == 1
    assert events[0]["decision"] == "DENY"
    assert "stg_epen_empleo" in events[0]["reason"]


def test_execute_governed_sql_audits_runtime_sql_error(tmp_path: Path) -> None:
    db_path = _create_test_duckdb(tmp_path / "test.duckdb")
    audit_log = tmp_path / "audit_queries.jsonl"

    with pytest.raises(duckdb.BinderException):
        execute_governed_sql(
            sql="SELECT nonexistent_column FROM mart_labor_kpis_region;",
            duckdb_path=db_path,
            audit_log_path=audit_log,
            actor="analyst",
        )

    events = [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines()]
    assert len(events) == 1
    assert events[0]["decision"] == "ERROR"
    assert events[0]["reason"] is not None


def test_execute_governed_sql_rejects_invalid_max_rows(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="max_rows"):
        execute_governed_sql(
            sql="SELECT * FROM mart_labor_kpis_region",
            duckdb_path=tmp_path / "missing.duckdb",
            audit_log_path=tmp_path / "audit.jsonl",
            max_rows=0,
        )
