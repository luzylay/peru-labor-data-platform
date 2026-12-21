"""Generate synthetic, PII-free INEI EPEN sample CSV and ingest it to Bronze Parquet."""

from pathlib import Path

import pandas as pd

from ingestion.config import get_settings
from ingestion.epen_loader import load_epen_csv_to_parquet


def build_synthetic_epen_dataframe() -> pd.DataFrame:
    """Return a deterministic, PII-free sample modeled after INEI EPEN labor fields."""
    rows = [
        (
            "EPEN-2025-Q1-0001", 2025, 1, "Lima", "Urbano", "M", 32,
            "Ocupado", "Formal", 3200.0, 120.5,
        ),
        (
            "EPEN-2025-Q1-0002", 2025, 1, "Lima", "Urbano", "F", 28,
            "Ocupado", "Formal", 2950.0, 115.0,
        ),
        (
            "EPEN-2025-Q1-0003", 2025, 1, "Lima", "Urbano", "M", 45,
            "Ocupado", "Informal", 1650.0, 130.0,
        ),
        (
            "EPEN-2025-Q1-0004", 2025, 1, "Lima", "Urbano", "F", 24,
            "Desocupado", "No Aplica", 0.0, 110.0,
        ),
        (
            "EPEN-2025-Q1-0005", 2025, 1, "Arequipa", "Urbano", "M", 38,
            "Ocupado", "Formal", 2800.0, 95.0,
        ),
        (
            "EPEN-2025-Q1-0006", 2025, 1, "Arequipa", "Urbano", "F", 35,
            "Ocupado", "Informal", 1500.0, 90.0,
        ),
        (
            "EPEN-2025-Q1-0007", 2025, 1, "Arequipa", "Rural", "M", 50,
            "Ocupado", "Informal", 1250.0, 80.0,
        ),
        (
            "EPEN-2025-Q1-0008", 2025, 1, "Cusco", "Urbano", "F", 31,
            "Ocupado", "Formal", 2400.0, 85.0,
        ),
        (
            "EPEN-2025-Q1-0009", 2025, 1, "Cusco", "Rural", "M", 41,
            "Ocupado", "Informal", 1180.0, 105.0,
        ),
        (
            "EPEN-2025-Q1-0010", 2025, 1, "Cusco", "Urbano", "F", 22,
            "Desocupado", "No Aplica", 0.0, 75.0,
        ),
        (
            "EPEN-2025-Q1-0011", 2025, 1, "Piura", "Urbano", "M", 29,
            "Ocupado", "Formal", 2300.0, 100.0,
        ),
        (
            "EPEN-2025-Q1-0012", 2025, 1, "Piura", "Rural", "F", 47,
            "Ocupado", "Informal", 1100.0, 92.0,
        ),
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "record_id",
            "anio",
            "trimestre",
            "departamento",
            "area",
            "sexo",
            "edad",
            "condicion_actividad",
            "formalidad",
            "ingreso_mensual",
            "factor_expansion",
        ],
    )


def run_sample_ingestion() -> Path:
    """Write synthetic CSV to data/raw and run the auditable Bronze Parquet loader."""
    settings = get_settings()
    settings.raw_data_dir.mkdir(parents=True, exist_ok=True)
    raw_csv = settings.raw_data_dir / "epen_sample_2025_q1.csv"
    bronze_parquet = settings.processed_data_dir / "epen_bronze.parquet"
    audit_log = settings.audit_log_dir / "ingestion_audit.jsonl"

    df = build_synthetic_epen_dataframe()
    df.to_csv(raw_csv, index=False, encoding="utf-8")

    return load_epen_csv_to_parquet(
        source_csv=raw_csv,
        output_parquet=bronze_parquet,
        encoding="utf-8",
        audit_log_path=audit_log,
        allowed_raw_dir=settings.raw_data_dir,
        allowed_output_dir=settings.processed_data_dir,
    )


if __name__ == "__main__":
    output = run_sample_ingestion()
    print(f"Bronze Parquet generated: {output}")
