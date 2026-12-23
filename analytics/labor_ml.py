"""Interpretable, auditable predictive model for labor informality risk (zero pickle artifacts)."""

import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ingestion.audit import utc_now_iso
from ingestion.config import get_settings

NUMERIC_FEATURES = ["age_years", "log_monthly_income"]
CATEGORICAL_FEATURES = ["gender_code", "survey_quarter_str"]


@dataclass(frozen=True)
class ModelAuditReport:
    """Immutable, auditable evaluation report for temporal informality risk classification."""

    run_id: str
    timestamp_utc: str
    model_type: str
    train_years: list[int]
    test_years: list[int]
    train_rows: int
    test_rows: int
    weighted_recall: float
    weighted_precision: float
    weighted_f1: float
    weighted_roc_auc: float
    weighted_accuracy: float
    confusion_matrix_unweighted: dict[str, int]
    feature_odds_ratios: dict[str, float]


def fetch_occupied_workers(
    parquet_path: Path,
    allowed_dir: Path | None = None,
) -> pd.DataFrame:
    """Read occupied workers from verified Bronze Parquet with path-containment validation."""
    resolved = parquet_path.resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Bronze Parquet not found: {parquet_path}")
    if resolved.suffix.lower() != ".parquet":
        raise ValueError(f"Expected a .parquet file, got: {parquet_path.name}")
    if allowed_dir is not None and not resolved.is_relative_to(allowed_dir.resolve()):
        raise ValueError(f"Path '{parquet_path}' escapes allowed directory '{allowed_dir}'.")

    raw = pd.read_parquet(
        resolved,
        columns=[
            "anio",
            "trimestre",
            "edad",
            "sexo",
            "condicion_actividad",
            "formalidad",
            "ingreso_mensual",
            "factor_expansion",
        ],
    )
    mask = (
        (raw["condicion_actividad"] == "Ocupado")
        & raw["formalidad"].isin(["Formal", "Informal"])
        & (raw["factor_expansion"] > 0)
    )
    filtered = raw.loc[mask].copy()
    if filtered.empty:
        raise ValueError("No occupied worker records found in Bronze Parquet.")

    return pd.DataFrame(
        {
            "survey_year": filtered["anio"].astype(int),
            "survey_quarter": filtered["trimestre"].astype(int),
            "age_years": filtered["edad"].astype(int),
            "gender_code": filtered["sexo"].astype(str).str.upper(),
            "monthly_income_pen": filtered["ingreso_mensual"].astype(float),
            "expansion_factor": filtered["factor_expansion"].astype(float),
            "is_informal": (filtered["formalidad"] == "Informal").astype(int),
        }
    )


def _prepare_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create leak-free, interpretable feature columns."""
    out = df.copy()
    out["log_monthly_income"] = np.log1p(out["monthly_income_pen"].astype(float).clip(lower=0.0))
    out["survey_quarter_str"] = "Q" + out["survey_quarter"].astype(int).astype(str)
    return out


def train_and_evaluate_informality_model(
    df: pd.DataFrame,
    train_max_year: int = 2025,
    report_path: Path | None = None,
) -> ModelAuditReport:
    """Train weighted LogisticRegression with strict temporal split (no data leakage)."""
    prepared = _prepare_features(df)

    train_df = prepared[prepared["survey_year"] <= train_max_year].copy()
    test_df = prepared[prepared["survey_year"] > train_max_year].copy()

    if train_df.empty or test_df.empty:
        raise ValueError(
            f"Temporal split at survey_year <= {train_max_year} produced an empty partition "
            f"(train={len(train_df)}, test={len(test_df)})."
        )

    feature_cols = NUMERIC_FEATURES + CATEGORICAL_FEATURES
    x_train = train_df[feature_cols]
    y_train = train_df["is_informal"].astype(int)
    w_train = train_df["expansion_factor"].astype(float)

    x_test = test_df[feature_cols]
    y_test = test_df["is_informal"].astype(int)
    w_test = test_df["expansion_factor"].astype(float)

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", drop="first", sparse_output=False),
                CATEGORICAL_FEATURES,
            ),
        ]
    )

    pipeline = Pipeline(
        steps=[
            ("preprocess", preprocessor),
            (
                "clf",
                LogisticRegression(
                    class_weight="balanced",
                    max_iter=1000,
                    random_state=42,
                ),
            ),
        ]
    )

    pipeline.fit(x_train, y_train, clf__sample_weight=w_train)

    y_pred = pipeline.predict(x_test)
    y_prob = pipeline.predict_proba(x_test)[:, 1]

    tn, fp, fn, tp = confusion_matrix(y_test, y_pred, labels=[0, 1]).ravel()

    feature_names = list(pipeline.named_steps["preprocess"].get_feature_names_out())
    coefs = pipeline.named_steps["clf"].coef_[0]
    odds_ratios = {
        name: round(math.exp(float(coef)), 4)
        for name, coef in sorted(
            zip(feature_names, coefs, strict=True),
            key=lambda item: abs(float(item[1])),
            reverse=True,
        )
    }

    report = ModelAuditReport(
        run_id=str(uuid4()),
        timestamp_utc=utc_now_iso(),
        model_type="LogisticRegression(class_weight='balanced', sample_weight=expansion_factor)",
        train_years=sorted(int(y) for y in train_df["survey_year"].unique()),
        test_years=sorted(int(y) for y in test_df["survey_year"].unique()),
        train_rows=len(train_df),
        test_rows=len(test_df),
        weighted_recall=round(float(recall_score(y_test, y_pred, sample_weight=w_test)), 4),
        weighted_precision=round(float(precision_score(y_test, y_pred, sample_weight=w_test)), 4),
        weighted_f1=round(float(f1_score(y_test, y_pred, sample_weight=w_test)), 4),
        weighted_roc_auc=round(float(roc_auc_score(y_test, y_prob, sample_weight=w_test)), 4),
        weighted_accuracy=round(float(accuracy_score(y_test, y_pred, sample_weight=w_test)), 4),
        confusion_matrix_unweighted={"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        feature_odds_ratios=odds_ratios,
    )

    if report_path is not None:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(asdict(report), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    return report


def main() -> None:
    """Run temporal informality risk training and write auditable JSON report."""
    settings = get_settings()
    parquet_path = settings.processed_data_dir / "epen_bronze.parquet"
    report_path = settings.audit_log_dir / "ml_eval_report.json"

    df = fetch_occupied_workers(parquet_path, allowed_dir=settings.processed_data_dir)
    report = train_and_evaluate_informality_model(
        df=df,
        train_max_year=2025,
        report_path=report_path,
    )
    print(
        f"Informality ML (Out-of-Time {report.test_years}): "
        f"Recall={report.weighted_recall:.2%}, Precision={report.weighted_precision:.2%}, "
        f"F1={report.weighted_f1:.2%}, ROC-AUC={report.weighted_roc_auc:.4f} "
        f"(train={report.train_rows:,}, test={report.test_rows:,})"
    )


if __name__ == "__main__":
    main()
