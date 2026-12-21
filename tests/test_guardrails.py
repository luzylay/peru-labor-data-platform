"""Unit tests for the read-only SQL guardrails."""

import pytest

from text_to_sql.guardrails import validate_read_only_sql


@pytest.mark.parametrize(
    "query",
    [
        "SELECT region, AVG(monthly_income) FROM gold_labor_kpis GROUP BY region;",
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
    ],
)
def test_blocks_unsafe_or_invalid_queries(query: str) -> None:
    result = validate_read_only_sql(query)
    assert result.is_valid is False
    assert result.reason is not None
