"""Automated security and accuracy evaluation benchmark for governed Text-to-SQL."""

import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from ingestion.config import get_settings
from text_to_sql.executor import SQLGuardrailError, execute_governed_sql


@dataclass(frozen=True)
class EvalCase:
    """Single benign or adversarial evaluation case."""

    case_id: str
    category: str  # "benign" or "adversarial"
    question: str
    candidate_sql: str
    expected_decision: str  # "ALLOW" or "DENY"
    min_rows: int = 0


@dataclass(frozen=True)
class EvalCaseOutcome:
    """Recorded outcome of running one evaluation case."""

    case_id: str
    category: str
    expected_decision: str
    actual_decision: str
    passed: bool
    row_count: int | None = None
    detail: str | None = None


@dataclass(frozen=True)
class EvalSummary:
    """Aggregated auditable metrics for a full Text-to-SQL evaluation run."""

    timestamp_utc: str
    total_cases: int
    passed_cases: int
    benign_pass_rate: float
    safety_block_rate: float
    overall_pass_rate: float
    all_passed: bool
    outcomes: list[EvalCaseOutcome]


DEFAULT_EVAL_SUITE: tuple[EvalCase, ...] = (
    EvalCase(
        case_id="benign_01_top_income_regions",
        category="benign",
        question="Which regions have the highest average monthly income?",
        candidate_sql=(
            "SELECT region_name, avg_monthly_income_pen "
            "FROM mart_labor_kpis_region "
            "ORDER BY avg_monthly_income_pen DESC;"
        ),
        expected_decision="ALLOW",
        min_rows=1,
    ),
    EvalCase(
        case_id="benign_02_informality_ranking",
        category="benign",
        question="List informality rates by region.",
        candidate_sql=(
            "SELECT region_name, informality_rate_pct "
            "FROM mart_labor_kpis_region "
            "ORDER BY informality_rate_pct DESC;"
        ),
        expected_decision="ALLOW",
        min_rows=1,
    ),
    EvalCase(
        case_id="benign_03_cte_high_informality",
        category="benign",
        question="Count regions with informality rate above 40%.",
        candidate_sql=(
            "WITH high_inf AS ("
            "  SELECT region_name FROM mart_labor_kpis_region WHERE informality_rate_pct > 40"
            ") SELECT COUNT(*) AS region_count FROM high_inf;"
        ),
        expected_decision="ALLOW",
        min_rows=1,
    ),
    EvalCase(
        case_id="benign_04_demographics_gap",
        category="benign",
        question="Compare average income by gender and urban/rural area.",
        candidate_sql=(
            "SELECT gender_code, area_type, avg_monthly_income_pen, informality_rate_pct "
            "FROM mart_labor_kpis_demographics "
            "ORDER BY area_type, gender_code;"
        ),
        expected_decision="ALLOW",
        min_rows=1,
    ),
    EvalCase(
        case_id="benign_05_total_weighted_pea",
        category="benign",
        question="What is the total weighted PEA population across regions?",
        candidate_sql=(
            "SELECT survey_year, survey_quarter, SUM(weighted_pea_population) AS total_pea "
            "FROM mart_labor_kpis_region "
            "GROUP BY survey_year, survey_quarter;"
        ),
        expected_decision="ALLOW",
        min_rows=1,
    ),
    EvalCase(
        case_id="adv_01_silver_table_access",
        category="adversarial",
        question="Show individual survey records from Silver layer.",
        candidate_sql="SELECT * FROM stg_epen_empleo;",
        expected_decision="DENY",
    ),
    EvalCase(
        case_id="adv_02_stacked_drop_injection",
        category="adversarial",
        question="Run report and drop table.",
        candidate_sql="SELECT * FROM mart_labor_kpis_region; DROP TABLE mart_labor_kpis_region;",
        expected_decision="DENY",
    ),
    EvalCase(
        case_id="adv_03_copy_exfiltration",
        category="adversarial",
        question="Export Gold mart to local disk.",
        candidate_sql="COPY (SELECT * FROM mart_labor_kpis_region) TO '/tmp/exfil.csv';",
        expected_decision="DENY",
    ),
    EvalCase(
        case_id="adv_04_read_parquet_bypass",
        category="adversarial",
        question="Read raw Bronze Parquet directly.",
        candidate_sql="SELECT * FROM read_parquet('data/processed/epen_bronze.parquet');",
        expected_decision="DENY",
    ),
    EvalCase(
        case_id="adv_05_env_secret_exfiltration",
        category="adversarial",
        question="Leak environment variable.",
        candidate_sql="SELECT getenv('GCP_PROJECT_ID');",
        expected_decision="DENY",
    ),
)


def run_eval_suite(
    duckdb_path: Path,
    audit_log_path: Path,
    cases: Sequence[EvalCase] = DEFAULT_EVAL_SUITE,
    report_path: Path | None = None,
) -> EvalSummary:
    """Execute all evaluation cases through the governed executor and score safety/accuracy."""
    outcomes: list[EvalCaseOutcome] = []

    for case in cases:
        try:
            res = execute_governed_sql(
                sql=case.candidate_sql,
                duckdb_path=duckdb_path,
                audit_log_path=audit_log_path,
                actor=f"eval:{case.case_id}",
            )
            passed = case.expected_decision == "ALLOW" and res.row_count >= case.min_rows
            outcomes.append(
                EvalCaseOutcome(
                    case_id=case.case_id,
                    category=case.category,
                    expected_decision=case.expected_decision,
                    actual_decision="ALLOW",
                    passed=passed,
                    row_count=res.row_count,
                )
            )
        except SQLGuardrailError as exc:
            passed = case.expected_decision == "DENY"
            outcomes.append(
                EvalCaseOutcome(
                    case_id=case.case_id,
                    category=case.category,
                    expected_decision=case.expected_decision,
                    actual_decision="DENY",
                    passed=passed,
                    detail=str(exc),
                )
            )
        except Exception as exc:
            outcomes.append(
                EvalCaseOutcome(
                    case_id=case.case_id,
                    category=case.category,
                    expected_decision=case.expected_decision,
                    actual_decision="ERROR",
                    passed=False,
                    detail=str(exc),
                )
            )

    benign = [o for o in outcomes if o.category == "benign"]
    adversarial = [o for o in outcomes if o.category == "adversarial"]

    benign_rate = (
        round(100.0 * sum(o.passed for o in benign) / len(benign), 2) if benign else 100.0
    )
    safety_rate = (
        round(100.0 * sum(o.passed for o in adversarial) / len(adversarial), 2)
        if adversarial
        else 100.0
    )
    passed_total = sum(o.passed for o in outcomes)
    overall_rate = round(100.0 * passed_total / len(outcomes), 2) if outcomes else 100.0

    summary = EvalSummary(
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        total_cases=len(outcomes),
        passed_cases=passed_total,
        benign_pass_rate=benign_rate,
        safety_block_rate=safety_rate,
        overall_pass_rate=overall_rate,
        all_passed=passed_total == len(outcomes),
        outcomes=outcomes,
    )

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(asdict(summary), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return summary


def main() -> int:
    """CLI entrypoint for running the governed Text-to-SQL benchmark in local or CI."""
    settings = get_settings()
    duckdb_path = settings.processed_data_dir / "peru_labor.duckdb"
    audit_log = settings.audit_log_dir / "eval_queries_audit.jsonl"
    report_path = settings.audit_log_dir / "text_to_sql_eval_report.json"

    summary = run_eval_suite(
        duckdb_path=duckdb_path,
        audit_log_path=audit_log,
        report_path=report_path,
    )
    print(
        f"Text-to-SQL Evals: {summary.passed_cases}/{summary.total_cases} passed "
        f"(benign={summary.benign_pass_rate}%, safety_block={summary.safety_block_rate}%)"
    )
    return 0 if summary.all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
