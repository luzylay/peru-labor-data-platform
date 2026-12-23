"""Unit tests for auditable Gold-layer chart data extraction."""

from pathlib import Path

import duckdb
import pytest

from analytics.generate_insights_chart import (
    _validate_chart_output_path,
    fetch_chart_datasets,
)


def test_fetch_chart_datasets_reads_gold_marts_read_only(tmp_path: Path) -> None:
    db_path = tmp_path / "test_gold.duckdb"
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE mart_labor_kpis_annual (
                survey_year BIGINT,
                region_name VARCHAR,
                quarters_covered BIGINT,
                sample_records BIGINT,
                informality_rate_pct NUMERIC,
                unemployment_rate_pct NUMERIC,
                avg_monthly_income_pen NUMERIC
            );
            INSERT INTO mart_labor_kpis_annual VALUES
                (2024, 'Lima Metropolitana', 4, 39838, 38.51, 8.47, 2045.65),
                (2025, 'Lima Metropolitana', 4, 39142, 37.30, 7.66, 2236.02),
                (2025, 'Resto Urbano', 4, 15000, 45.00, 6.00, 1800.00);

            CREATE TABLE mart_labor_kpis_age_group (
                survey_year BIGINT,
                survey_quarter BIGINT,
                age_group VARCHAR,
                gender_code VARCHAR,
                sample_records BIGINT,
                informality_rate_pct NUMERIC,
                unemployment_rate_pct NUMERIC,
                avg_monthly_income_pen NUMERIC
            );
            INSERT INTO mart_labor_kpis_age_group VALUES
                (2025, 1, '14-24', 'F', 500, 30.0, 12.0, 1100.0),
                (2025, 2, '14-24', 'F', 550, 29.5, 11.0, 1150.0),
                (2025, 2, '14-24', 'M', 600, 32.0, 10.0, 1400.0);
            """
        )

    annual_df, age_df = fetch_chart_datasets(db_path)

    assert list(annual_df["survey_year"]) == [2024, 2025]
    assert int(annual_df["sample_records"].sum()) == 78980
    # Latest quarter filter must return only 2025 Q2
    assert set(age_df["survey_quarter"]) == {2}
    assert len(age_df) == 2


def test_validate_chart_output_path_blocks_traversal_and_non_png(tmp_path: Path) -> None:
    allowed = tmp_path / "assets"
    allowed.mkdir()

    with pytest.raises(ValueError, match=r"\.png"):
        _validate_chart_output_path(allowed / "chart.svg", allowed_output_dir=allowed)

    with pytest.raises(ValueError, match="escapes allowed directory"):
        _validate_chart_output_path(tmp_path / "outside.png", allowed_output_dir=allowed)
