"""Starter Bronze-layer loader for INEI EPEN CSV datasets."""

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize raw CSV column names to lowercase snake_case."""
    renamed = df.copy()
    renamed.columns = [
        str(col).strip().lower().replace(" ", "_").replace("-", "_")
        for col in renamed.columns
    ]
    return renamed


def load_epen_csv_to_parquet(
    source_csv: Path,
    output_parquet: Path,
    encoding: str = "latin-1",
) -> Path:
    """Read a raw INEI EPEN CSV file, add ingestion metadata, and write Bronze Parquet."""
    if not source_csv.exists():
        raise FileNotFoundError(f"Source CSV not found: {source_csv}")

    df = pd.read_csv(source_csv, encoding=encoding, low_memory=False)
    df = normalize_column_names(df)
    df["_ingested_at_utc"] = datetime.now(timezone.utc).isoformat()
    df["_source_file"] = source_csv.name

    output_parquet.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(output_parquet, index=False)
    return output_parquet
