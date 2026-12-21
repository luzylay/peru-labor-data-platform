"""Unit tests for the read-only SQL guardrails."""

import pytest

from text_to_sql.guardrails import validate_read_only_sql


@pytest.mark.parametrize(
    "query",
    [
        "SELECT region, AVG(monthly_income) FROM gold_labor_kpis GROUP BY region;",
        "SELECT\n  region,\n  COUNT(*)\nFROM gold_labor_kpis\nGROUP BY region",
        "WITH base AS (SELECT * FROM gold_employment) SELECT COUNT(*) FROM base",
        "-- Monthly summary\nSELECT year, unemployment_rate FROM gold_kpis ORDER BY year DESC",
    ],
)
def test_allows_valid_read_only_queries(query: str) -> None:
    result = validate_read_only_sql(query)
    assert result.is_valid is True
    assert result.reason is None


@pytest.mark.parametrize(
    "query",
    [
        "",
        "   ",
        "-- only a comment",
        "DROP TABLE gold_labor_kpis;",
        "DELETE FROM gold_labor_kpis WHERE year = 2025;",
        "UPDATE gold_labor_kpis SET income = 0;",
        "INSERT INTO gold_labor_kpis VALUES (1, 2);",
        "SELECT * FROM gold_kpis; DROP TABLE gold_kpis;",
        "WITH x AS (SELECT 1) DELETE FROM gold_kpis;",
        "COPY (SELECT * FROM gold_kpis) TO '/tmp/leak.csv';",
        "ATTACH '/tmp/evil.db' AS evil;",
        "PRAGMA show_tables;",
        "EXPORT DATABASE '/tmp/dump';",
        "SELECT * FROM read_parquet('data/raw/secret.parquet');",
        "SELECT * FROM read_csv_auto('/etc/passwd');",
        "SELECT getenv('GCP_PROJECT_ID');",
        "SELECT * INTO new_table FROM gold_kpis;",
    ],
)
def test_blocks_unsafe_or_invalid_queries(query: str) -> None:
    result = validate_read_only_sql(query)
    assert result.is_valid is False
    assert result.reason is not None


def test_enforces_gold_table_allowlist() -> None:
    allowlist = {"epen_gold.labor_kpis", "gold_employment"}

    allowed_query = (
        "WITH filtered AS (SELECT * FROM epen_gold.labor_kpis WHERE year = 2025) "
        "SELECT COUNT(*) FROM filtered"
    )
    allowed_result = validate_read_only_sql(allowed_query, allowed_tables=allowlist)
    assert allowed_result.is_valid is True
    assert allowed_result.referenced_tables == ("epen_gold.labor_kpis",)

    blocked_query = "SELECT * FROM epen_bronze.raw_epen"
    blocked_result = validate_read_only_sql(blocked_query, allowed_tables=allowlist)
    assert blocked_result.is_valid is False
    assert "epen_bronze.raw_epen" in (blocked_result.reason or "")


def test_blocks_overly_long_queries() -> None:
    huge_query = "SELECT " + ("a, " * 2000) + "1 FROM gold_kpis"
    result = validate_read_only_sql(huge_query, max_length=200)
    assert result.is_valid is False
    assert "maximum allowed length" in (result.reason or "")
