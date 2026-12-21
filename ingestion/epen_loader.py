"""Auditable Bronze-layer loader for INEI EPEN CSV datasets."""

from pathlib import Path
from uuid import uuid4

import pandas as pd

from ingestion.audit import (
    IngestionAuditEvent,
    append_ingestion_audit_event,
    compute_file_sha256,
    utc_now_iso,
)


def normalize_column_names(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize raw CSV column names to lowercase snake_case."""
    renamed = df.copy()
    renamed.columns = [
        str(col).strip().lower().replace(" ", "_").replace("-", "_")
        for col in renamed.columns
    ]
    return renamed


def _validate_path_within_base(path: Path, allowed_base_dir: Path | None) -> Path:
    """Resolve path and ensure it does not escape allowed_base_dir when provided."""
    resolved = path.resolve()
    if allowed_base_dir is not None:
        base_resolved = allowed_base_dir.resolve()
        if not resolved.is_relative_to(base_resolved):
            raise ValueError(
                f"Path '{path}' escapes allowed directory '{allowed_base_dir}'."
            )
    return resolved


def load_epen_csv_to_parquet(
    source_csv: Path,
    output_parquet: Path,
    encoding: str = "latin-1",
    audit_log_path: Path | None = None,
    allowed_raw_dir: Path | None = None,
    allowed_output_dir: Path | None = None,
) -> Path:
    """Read a raw INEI EPEN CSV, attach lineage metadata, write Bronze Parquet, and audit."""
    resolved_source = _validate_path_within_base(source_csv, allowed_raw_dir)
    resolved_output = _validate_path_within_base(output_parquet, allowed_output_dir)

    if not resolved_source.is_file():
        raise FileNotFoundError(f"Source CSV not found: {source_csv}")
    if resolved_source.suffix.lower() != ".csv":
        raise ValueError(f"Expected a .csv source file, got: {resolved_source.name}")

    run_id = str(uuid4())
    ingested_at = utc_now_iso()
    source_sha256 = compute_file_sha256(resolved_source)

    try:
        df = pd.read_csv(resolved_source, encoding=encoding, low_memory=False)
        if df.empty:
            raise ValueError(f"Source CSV contains no data rows: {resolved_source.name}")

        df = normalize_column_names(df)
        data_columns = list(df.columns)
        df["_ingestion_run_id"] = run_id
        df["_ingested_at_utc"] = ingested_at
        df["_source_file"] = resolved_source.name
        df["_source_sha256"] = source_sha256

        resolved_output.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(resolved_output, index=False)
        output_sha256 = compute_file_sha256(resolved_output)

        if audit_log_path is not None:
            append_ingestion_audit_event(
                audit_log_path,
                IngestionAuditEvent(
                    run_id=run_id,
                    timestamp_utc=ingested_at,
                    source_file=resolved_source.name,
                    source_sha256=source_sha256,
                    output_file=resolved_output.name,
                    output_sha256=output_sha256,
                    row_count=len(df),
                    column_count=len(data_columns),
                    columns=data_columns,
                    status="SUCCESS",
                ),
            )
        return resolved_output
    except Exception as exc:
        if audit_log_path is not None:
            append_ingestion_audit_event(
                audit_log_path,
                IngestionAuditEvent(
                    run_id=run_id,
                    timestamp_utc=ingested_at,
                    source_file=resolved_source.name,
                    source_sha256=source_sha256,
                    output_file=resolved_output.name,
                    output_sha256=None,
                    row_count=0,
                    column_count=0,
                    columns=[],
                    status="FAILED",
                    error=str(exc),
                ),
            )
        raise
