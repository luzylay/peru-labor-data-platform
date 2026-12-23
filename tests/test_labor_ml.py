"""Unit tests for temporal informality ML model and prescriptive What-If simulator."""

import json
from pathlib import Path

import pandas as pd
import pytest

from analytics.labor_ml import train_and_evaluate_informality_model
from analytics.prescriptive_simulator import simulate_formalization_scenarios


def _build_synthetic_occupied_df() -> pd.DataFrame:
    rows = []
    for year in (2024, 2025, 2026):
        for quarter in (1, 2):
            for idx in range(20):
                # Lower income & older workers have higher informality in synthetic signal
                is_informal = 1 if idx < 10 else 0
                income = 950.0 + (idx * 25.0) if is_informal else 2600.0 + (idx * 40.0)
                age = 48 + (idx % 10) if is_informal else 30 + (idx % 10)
                gender = "F" if idx % 2 == 0 else "M"
                rows.append(
                    {
                        "survey_year": year,
                        "survey_quarter": quarter,
                        "age_years": age,
                        "gender_code": gender,
                        "monthly_income_pen": income,
                        "expansion_factor": 100.0 + idx,
                        "is_informal": is_informal,
                    }
                )
    return pd.DataFrame(rows)


def test_train_and_evaluate_temporal_split_and_audit_report(tmp_path: Path) -> None:
    df = _build_synthetic_occupied_df()
    report_path = tmp_path / "ml_eval_report.json"

    report = train_and_evaluate_informality_model(
        df=df,
        train_max_year=2025,
        report_path=report_path,
    )

    assert report.train_years == [2024, 2025]
    assert report.test_years == [2026]
    assert report.train_rows == 80
    assert report.test_rows == 40
    assert 0.0 <= report.weighted_recall <= 1.0
    assert 0.0 <= report.weighted_precision <= 1.0
    assert 0.0 <= report.weighted_f1 <= 1.0
    assert 0.5 <= report.weighted_roc_auc <= 1.0
    assert len(report.feature_odds_ratios) >= 2

    saved = json.loads(report_path.read_text(encoding="utf-8"))
    assert saved["test_years"] == [2026]
    assert saved["weighted_roc_auc"] == report.weighted_roc_auc


def test_train_rejects_empty_out_of_time_partition() -> None:
    df = _build_synthetic_occupied_df()
    with pytest.raises(ValueError, match="empty partition"):
        train_and_evaluate_informality_model(df=df, train_max_year=2026)


def test_prescriptive_simulator_ranks_highest_impact_cohort_first(tmp_path: Path) -> None:
    cohorts = pd.DataFrame(
        [
            {
                "survey_year": 2026,
                "survey_quarter": 2,
                "age_group": "45+",
                "gender_code": "F",
                "weighted_employed": 100000.0,
                "weighted_informal": 50000.0,
            },
            {
                "survey_year": 2026,
                "survey_quarter": 2,
                "age_group": "14-24",
                "gender_code": "M",
                "weighted_employed": 40000.0,
                "weighted_informal": 15000.0,
            },
        ]
    )
    report_path = tmp_path / "prescriptive.json"

    report = simulate_formalization_scenarios(
        cohorts_df=cohorts,
        target_formalization_rate=0.20,
        report_path=report_path,
    )

    assert report.period == "2026-Q2"
    assert report.recommended_top_lever == "45+ (F)"
    assert report.scenarios[0].rank == 1
    assert report.scenarios[0].estimated_workers_formalized == 10000
    assert report.scenarios[0].city_informality_reduction_pp > 0
    assert report.scenarios[0].projected_city_informality_pct < report.baseline_city_informality_pct
    assert report_path.is_file()


def test_prescriptive_simulator_rejects_invalid_rate() -> None:
    cohorts = pd.DataFrame(
        [
            {
                "survey_year": 2026,
                "survey_quarter": 2,
                "age_group": "45+",
                "gender_code": "F",
                "weighted_employed": 100.0,
                "weighted_informal": 50.0,
            }
        ]
    )
    with pytest.raises(ValueError, match="target_formalization_rate"):
        simulate_formalization_scenarios(cohorts_df=cohorts, target_formalization_rate=0.0)
