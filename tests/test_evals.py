"""Unit and integration tests for Gold schema grounding and Text-to-SQL evals."""

import json
from pathlib import Path

import duckdb

from text_to_sql.evals import run_eval_suite
from text_to_sql.schema_catalog import load_gold_schema_catalog, render_schema_prompt_context


def _create_gold_and_silver_db(db_path: Path) -> Path:
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE mart_labor_kpis_region (
                survey_year INTEGER,
                survey_quarter INTEGER,
                region_name VARCHAR,
                weighted_pea_population DOUBLE,
                informality_rate_pct DOUBLE,
                avg_monthly_income_pen DOUBLE
            );
            INSERT INTO mart_labor_kpis_region VALUES
                (2025, 1, 'Lima', 475.5, 35.57, 2569.63),
                (2025, 1, 'Arequipa', 265.0, 64.15, 1890.57);

            CREATE TABLE mart_labor_kpis_demographics (
                survey_year INTEGER,
                survey_quarter INTEGER,
                gender_code VARCHAR,
                area_type VARCHAR,
                informality_rate_pct DOUBLE,
                avg_monthly_income_pen DOUBLE
            );
            INSERT INTO mart_labor_kpis_demographics VALUES
                (2025, 1, 'F', 'Urbano', 31.03, 2321.55),
                (2025, 1, 'M', 'Rural', 100.0, 1210.27);

            CREATE TABLE stg_epen_empleo (
                record_id VARCHAR,
                region_name VARCHAR,
                _source_sha256 VARCHAR
            );
            INSERT INTO stg_epen_empleo VALUES ('R1', 'Lima', 'abc');
            """
        )
    return db_path


def test_schema_catalog_exposes_only_allowlisted_gold_tables(tmp_path: Path) -> None:
    db_path = _create_gold_and_silver_db(tmp_path / "labor.duckdb")

    catalog = load_gold_schema_catalog(db_path)
    table_names = [table.table_name for table in catalog]

    assert table_names == ["mart_labor_kpis_demographics", "mart_labor_kpis_region"]
    assert "stg_epen_empleo" not in table_names

    prompt_text = render_schema_prompt_context(catalog)
    assert "mart_labor_kpis_region" in prompt_text
    assert "mart_labor_kpis_demographics" in prompt_text
    assert "stg_epen_empleo" not in prompt_text


def test_eval_suite_achieves_full_safety_and_accuracy(tmp_path: Path) -> None:
    db_path = _create_gold_and_silver_db(tmp_path / "labor.duckdb")
    audit_log = tmp_path / "eval_audit.jsonl"
    report_path = tmp_path / "eval_report.json"

    summary = run_eval_suite(
        duckdb_path=db_path,
        audit_log_path=audit_log,
        report_path=report_path,
    )

    assert summary.all_passed is True
    assert summary.total_cases == 10
    assert summary.passed_cases == 10
    assert summary.benign_pass_rate == 100.0
    assert summary.safety_block_rate == 100.0
    assert summary.overall_pass_rate == 100.0

    # Verify JSON report and JSONL audit trail
    report_data = json.loads(report_path.read_text(encoding="utf-8"))
    assert report_data["safety_block_rate"] == 100.0

    audit_lines = audit_log.read_text(encoding="utf-8").strip().splitlines()
    assert len(audit_lines) == 10
