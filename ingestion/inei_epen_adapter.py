"""Official INEI EPEN (Modulo 76) ZIP/CSV adapter into the auditable Bronze Parquet schema."""

import hashlib
import zipfile
from collections.abc import Sequence
from pathlib import Path
from uuid import uuid4

import pandas as pd

from ingestion.audit import (
    IngestionAuditEvent,
    append_ingestion_audit_event,
    compute_file_sha256,
    utc_now_iso,
)
from ingestion.config import get_settings

REGION_MAP: dict[str, str] = {
    "1": "Lima Metropolitana",
    "2": "Resto Urbano",
    "3": "Rural",
}

AREA_MAP: dict[str, str] = {
    "1": "Urbano",
    "2": "Urbano",
    "3": "Rural",
}

SEX_MAP: dict[str, str] = {
    "1": "M",
    "2": "F",
}

EMPLOYMENT_MAP: dict[str, str] = {
    "1": "Ocupado",
    "2": "Desocupado",
    "3": "Desocupado",
    "4": "Inactivo",
}


def _clean_code(series: pd.Series) -> pd.Series:
    """Normalize coded INEI columns to clean string tokens without trailing .0."""
    return (
        series.astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )


def _find_expansion_factor_col(columns: Sequence[str]) -> str:
    """Detect the quarterly INEI expansion factor column (e.g., fa_jja26, fa_efm26)."""
    for col in columns:
        lower = col.lower()
        if lower.startswith("fa_") or lower == "factor_expansion":
            return col
    raise ValueError("Could not find expansion factor column (fa_*) in INEI EPEN file.")


def _read_raw_inei_file(path: Path, encoding: str = "latin-1") -> tuple[pd.DataFrame, str]:
    """Read raw INEI EPEN data from a .zip (first CSV inside) or .csv file."""
    if not path.is_file():
        raise FileNotFoundError(f"INEI EPEN file not found: {path}")

    suffix = path.suffix.lower()
    if suffix == ".zip":
        with zipfile.ZipFile(path, "r") as archive:
            csv_members = [m for m in archive.namelist() if m.lower().endswith(".csv")]
            if not csv_members:
                raise ValueError(f"No CSV file found inside ZIP archive: {path.name}")
            member = csv_members[0]
            with archive.open(member) as handle:
                df = pd.read_csv(handle, encoding=encoding, low_memory=False)
            return df, f"{path.name}::{Path(member).name}"
    if suffix == ".csv":
        return pd.read_csv(path, encoding=encoding, low_memory=False), path.name

    raise ValueError(f"Unsupported INEI EPEN file type: {path.name}")


def transform_inei_epen_dataframe(
    raw_df: pd.DataFrame,
    source_label: str,
    source_sha256: str,
    run_id: str,
    ingested_at: str,
) -> pd.DataFrame:
    """Map raw INEI EPEN Modulo 76 columns to the canonical PII-free Bronze schema."""
    df = raw_df.copy()
    fa_col = _find_expansion_factor_col(list(df.columns))

    # Keep habitual residents (RESIDENT == 1) when column exists
    if "RESIDENT" in df.columns:
        df = df[_clean_code(df["RESIDENT"]) == "1"].copy()

    # Numeric conversions
    anio = pd.to_numeric(df["ANIO"], errors="coerce")
    mes = pd.to_numeric(df["MES"], errors="coerce")
    edad = pd.to_numeric(df["C208"], errors="coerce")
    ingreso = pd.to_numeric(df["INGTOT"], errors="coerce").fillna(0.0).clip(lower=0.0)
    factor = pd.to_numeric(df[fa_col], errors="coerce")

    region_code = _clean_code(df["REGION"])
    sex_code = _clean_code(df["C207"])
    ocup_code = _clean_code(df["OCUP300"])
    c311_code = _clean_code(df["C311"]) if "C311" in df.columns else pd.Series("", index=df.index)
    c312_code = _clean_code(df["C312"]) if "C312" in df.columns else pd.Series("", index=df.index)

    employment = ocup_code.map(EMPLOYMENT_MAP)
    is_formal = c311_code.isin(["1", "2", "3"]) | c312_code.isin(["1", "2"])

    formalidad = pd.Series("No Aplica", index=df.index, dtype="object")
    occupied_mask = employment == "Ocupado"
    formalidad.loc[occupied_mask & is_formal] = "Formal"
    formalidad.loc[occupied_mask & ~is_formal] = "Informal"

    # Build deterministic, anonymized record_id (no PII)
    panel_key = (
        _clean_code(df["LLAVE_PANEL"])
        if "LLAVE_PANEL" in df.columns
        else df.index.astype(str)
    )
    person_code = _clean_code(df["C201"]) if "C201" in df.columns else "0"
    raw_keys = (
        source_label
        + "|"
        + anio.fillna(0).astype(int).astype(str)
        + "|"
        + mes.fillna(0).astype(int).astype(str)
        + "|"
        + panel_key
        + "|"
        + person_code
        + "|"
        + df.index.astype(str)
    )
    record_ids = raw_keys.map(
        lambda val: hashlib.sha256(val.encode("utf-8")).hexdigest()[:24]
    )

    canonical = pd.DataFrame(
        {
            "record_id": record_ids,
            "anio": anio,
            "trimestre": ((mes - 1) // 3 + 1),
            "departamento": region_code.map(REGION_MAP),
            "area": region_code.map(AREA_MAP),
            "sexo": sex_code.map(SEX_MAP),
            "edad": edad,
            "condicion_actividad": employment,
            "formalidad": formalidad,
            "ingreso_mensual": ingreso,
            "factor_expansion": factor,
            "_ingestion_run_id": run_id,
            "_ingested_at_utc": ingested_at,
            "_source_file": source_label,
            "_source_sha256": source_sha256,
        }
    )

    # Filter to valid working-age (14..98) records with valid mapped fields
    valid_mask = (
        canonical["anio"].notna()
        & canonical["trimestre"].isin([1, 2, 3, 4])
        & canonical["departamento"].notna()
        & canonical["area"].notna()
        & canonical["sexo"].notna()
        & canonical["edad"].between(14, 98)
        & canonical["condicion_actividad"].notna()
        & canonical["factor_expansion"].notna()
        & (canonical["factor_expansion"] > 0)
    )
    canonical = canonical.loc[valid_mask].copy()
    canonical["anio"] = canonical["anio"].astype(int)
    canonical["trimestre"] = canonical["trimestre"].astype(int)
    canonical["edad"] = canonical["edad"].astype(int)
    return canonical


def ingest_official_inei_files(
    source_paths: Sequence[Path],
    output_parquet: Path,
    audit_log_path: Path | None = None,
) -> Path:
    """Ingest one or more official INEI EPEN ZIP/CSV files into Bronze Parquet with audit logs."""
    if not source_paths:
        raise ValueError("At least one INEI EPEN source file is required.")

    run_id = str(uuid4())
    ingested_at = utc_now_iso()
    frames: list[pd.DataFrame] = []
    source_hashes: list[str] = []

    for src in source_paths:
        src_sha256 = compute_file_sha256(src)
        source_hashes.append(src_sha256)
        raw_df, label = _read_raw_inei_file(src)
        mapped = transform_inei_epen_dataframe(
            raw_df=raw_df,
            source_label=label,
            source_sha256=src_sha256,
            run_id=run_id,
            ingested_at=ingested_at,
        )
        frames.append(mapped)

    combined = pd.concat(frames, ignore_index=True)
    if combined.empty:
        raise ValueError("No valid working-age EPEN records found in provided source files.")

    output_parquet.parent.mkdir(parents=True, exist_ok=True)
    combined.to_parquet(output_parquet, index=False)
    output_sha256 = compute_file_sha256(output_parquet)

    if audit_log_path is not None:
        append_ingestion_audit_event(
            audit_log_path,
            IngestionAuditEvent(
                run_id=run_id,
                timestamp_utc=ingested_at,
                source_file=", ".join(p.name for p in source_paths),
                source_sha256=",".join(source_hashes),
                output_file=output_parquet.name,
                output_sha256=output_sha256,
                row_count=len(combined),
                column_count=len(combined.columns),
                columns=list(combined.columns),
                status="SUCCESS",
            ),
        )
    return output_parquet


CALENDAR_QUARTER_ZIPS_2023_2026: tuple[str, ...] = (
    # Non-overlapping calendar quarters with full schema including C312 (SUNAT formality)
    "869-Modulo76.zip",   # 2023 Q4 (Oct-Nov-Dic)
    "904-Modulo76.zip",   # 2024 Q1 (Ene-Feb-Mar)
    "915-Modulo76.zip",   # 2024 Q2 (Abr-May-Jun)
    "921-Modulo76.zip",   # 2024 Q3 (Jul-Ago-Set)
    "929-Modulo76.zip",   # 2024 Q4 (Oct-Nov-Dic)
    "964-Modulo76.zip",   # 2025 Q1 (Ene-Feb-Mar)
    "977-Modulo76.zip",   # 2025 Q2 (Abr-May-Jun)
    "986-Modulo76.zip",   # 2025 Q3 (Jul-Ago-Set)
    "995-Modulo76.zip",   # 2025 Q4 (Oct-Nov-Dic)
    "1029-Modulo76.zip",  # 2026 Q1 (Ene-Feb-Mar)
    "1040-Modulo76.zip",  # 2026 Q2 (Abr-May-Jun)
)


if __name__ == "__main__":
    settings = get_settings()
    epen_dir = Path("Datos Abiertos Perú (EPEN)")
    selected_zips = [epen_dir / name for name in CALENDAR_QUARTER_ZIPS_2023_2026]
    out_parquet = settings.processed_data_dir / "epen_bronze.parquet"
    audit_log = settings.audit_log_dir / "ingestion_audit.jsonl"

    result = ingest_official_inei_files(
        source_paths=selected_zips,
        output_parquet=out_parquet,
        audit_log_path=audit_log,
    )
    print(f"Official INEI EPEN Bronze Parquet generated: {result}")
