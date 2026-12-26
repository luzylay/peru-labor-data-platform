"""Prescriptive What-If policy simulator for targeted labor formalization impact."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

import duckdb
import pandas as pd

from ingestion.audit import utc_now_iso
from ingestion.config import get_settings

LATEST_OCCUPIED_COHORTS_QUERY = """
WITH latest_period AS (
    SELECT survey_year, survey_quarter
    FROM mart_labor_kpis_age_group
    ORDER BY survey_year DESC, survey_quarter DESC
    LIMIT 1
)
SELECT
    a.survey_year,
    a.survey_quarter,
    a.age_group,
    a.gender_code,
    CAST(
        a.weighted_pea_population * (1.0 - a.unemployment_rate_pct / 100.0)
        AS DOUBLE
    ) AS weighted_employed,
    CAST(
        a.weighted_pea_population
        * (1.0 - a.unemployment_rate_pct / 100.0)
        * (a.informality_rate_pct / 100.0)
        AS DOUBLE
    ) AS weighted_informal
FROM mart_labor_kpis_age_group AS a
INNER JOIN latest_period AS p
    ON a.survey_year = p.survey_year
   AND a.survey_quarter = p.survey_quarter
ORDER BY a.age_group, a.gender_code
"""


@dataclass(frozen=True)
class PrescriptiveScenario:
    """Quantified impact of formalizing a target fraction of a specific demographic cohort."""

    rank: int
    cohort_label: str
    age_group: str
    gender_code: str
    target_formalization_pct: float
    cohort_informality_rate_pct: float
    estimated_workers_formalized: int
    baseline_city_informality_pct: float
    projected_city_informality_pct: float
    city_informality_reduction_pp: float


@dataclass(frozen=True)
class PrescriptiveAuditReport:
    """Immutable audit output of a What-If formalization simulation run."""

    run_id: str
    timestamp_utc: str
    period: str
    target_formalization_pct: float
    baseline_city_informality_pct: float
    total_weighted_employed: int
    recommended_top_lever: str
    scenarios: list[PrescriptiveScenario]


def fetch_latest_occupied_cohorts(duckdb_path: Path) -> pd.DataFrame:
    """Read latest-quarter occupied cohorts in sandboxed read-only DuckDB mode."""
    if not duckdb_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {duckdb_path}")

    with duckdb.connect(
        str(duckdb_path),
        read_only=True,
        config={"enable_external_access": False},
    ) as conn:
        df = conn.execute(LATEST_OCCUPIED_COHORTS_QUERY).fetchdf()

    if df.empty:
        raise ValueError("No latest-quarter occupied cohorts found in mart_labor_kpis_age_group.")
    return df


def simulate_formalization_scenarios(
    cohorts_df: pd.DataFrame,
    target_formalization_rate: float = 0.15,
    report_path: Path | None = None,
) -> PrescriptiveAuditReport:
    """Simulate formalizing a target share of informal workers in each cohort and rank impact."""
    if not (0.0 < target_formalization_rate <= 1.0):
        raise ValueError("target_formalization_rate must be in (0, 1].")

    total_employed = float(cohorts_df["weighted_employed"].sum())
    total_informal = float(cohorts_df["weighted_informal"].sum())
    if total_employed <= 0:
        raise ValueError("Total weighted employed population must be positive.")

    baseline_pct = round(100.0 * total_informal / total_employed, 2)
    latest_y = int(cohorts_df["survey_year"].iloc[0])
    latest_q = int(cohorts_df["survey_quarter"].iloc[0])

    raw_scenarios: list[dict[str, object]] = []
    for _, row in cohorts_df.iterrows():
        cohort_emp = float(row["weighted_employed"])
        cohort_inf = float(row["weighted_informal"])
        formalized = cohort_inf * target_formalization_rate
        projected_pct = round(100.0 * (total_informal - formalized) / total_employed, 2)
        reduction_pp = round(baseline_pct - projected_pct, 2)
        cohort_rate = round(100.0 * cohort_inf / cohort_emp, 2) if cohort_emp > 0 else 0.0

        age_group = str(row["age_group"])
        gender_code = str(row["gender_code"])
        raw_scenarios.append(
            {
                "cohort_label": f"{age_group} ({gender_code})",
                "age_group": age_group,
                "gender_code": gender_code,
                "target_formalization_pct": round(target_formalization_rate * 100.0, 1),
                "cohort_informality_rate_pct": cohort_rate,
                "estimated_workers_formalized": round(formalized),
                "baseline_city_informality_pct": baseline_pct,
                "projected_city_informality_pct": projected_pct,
                "city_informality_reduction_pp": reduction_pp,
            }
        )

    raw_scenarios.sort(
        key=lambda item: (
            int(item["estimated_workers_formalized"]),
            float(item["cohort_informality_rate_pct"]),
        ),
        reverse=True,
    )

    ranked = [
        PrescriptiveScenario(rank=idx, **item)  # type: ignore[arg-type]
        for idx, item in enumerate(raw_scenarios, start=1)
    ]

    report = PrescriptiveAuditReport(
        run_id=str(uuid4()),
        timestamp_utc=utc_now_iso(),
        period=f"{latest_y}-Q{latest_q}",
        target_formalization_pct=round(target_formalization_rate * 100.0, 1),
        baseline_city_informality_pct=baseline_pct,
        total_weighted_employed=round(total_employed),
        recommended_top_lever=ranked[0].cohort_label,
        scenarios=ranked,
    )

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(asdict(report), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return report


def main() -> None:
    """Run prescriptive What-If simulation over latest quarter and write auditable JSON."""
    settings = get_settings()
    db_path = settings.processed_data_dir / "peru_labor.duckdb"
    report_path = settings.audit_log_dir / "prescriptive_simulation_report.json"

    cohorts_df = fetch_latest_occupied_cohorts(db_path)
    report = simulate_formalization_scenarios(
        cohorts_df=cohorts_df,
        target_formalization_rate=0.15,
        report_path=report_path,
    )
    top = report.scenarios[0]
    print(
        f"Prescriptive What-If ({report.period}, target={report.target_formalization_pct}%): "
        f"Top lever = {top.cohort_label} -> formalizes ~{top.estimated_workers_formalized:,} "
        f"workers, cutting city informality from {top.baseline_city_informality_pct}% to "
        f"{top.projected_city_informality_pct}% (-{top.city_informality_reduction_pp} pp)"
    )


if __name__ == "__main__":
    main()
