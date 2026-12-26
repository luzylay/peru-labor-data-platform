"""Unit tests for the official INEI EPEN Módulo 76 ZIP/CSV adapter."""

import json
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from ingestion.inei_epen_adapter import ingest_official_inei_files


def test_ingest_official_inei_zip_maps_dictionary_codes_and_audits(tmp_path: Path) -> None:
    csv_content = (
        "ANIO,MES,REGION,LLAVE_PANEL,C201,C207,C208,C311,C312,OCUP300,INGTOT,RESIDENT,fa_jja26\n"
        "2026,6,1,202606001,1,1,35,5,1,1,3200,1,450.5\n"
        "2026,6,1,202606002,2,2,28, ,3,1,1400,1,420.0\n"
        "2026,6,1,202606003,3,2,22, , ,2, ,1,380.0\n"
        "2026,6,1,202606004,4,1,10, , ,0, ,1,300.0\n"
        "2026,6,1,202606005,5,1,40,5,1,1,2500,0,300.0\n"
    )
    zip_path = tmp_path / "sample_inei.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("Trim Jun-Jul-Ago26.csv", csv_content)

    out_parquet = tmp_path / "epen_bronze.parquet"
    audit_log = tmp_path / "ingestion_audit.jsonl"

    result = ingest_official_inei_files(
        source_paths=[zip_path],
        output_parquet=out_parquet,
        audit_log_path=audit_log,
    )

    df = pd.read_parquet(result)
    # Row 4 (age 10) and Row 5 (RESIDENT=0) must be filtered out -> 3 valid rows
    assert len(df) == 3
    assert set(df["departamento"]) == {"Lima Metropolitana"}
    assert set(df["area"]) == {"Urbano"}
    assert list(df["sexo"]) == ["M", "F", "F"]
    assert list(df["condicion_actividad"]) == ["Ocupado", "Ocupado", "Desocupado"]
    assert list(df["formalidad"]) == ["Formal", "Informal", "No Aplica"]
    assert df["record_id"].nunique() == 3

    records = [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 1
    assert records[0]["status"] == "SUCCESS"
    assert records[0]["row_count"] == 3


def test_ingest_official_inei_blocks_zip_slip_member(tmp_path: Path) -> None:
    evil_zip = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil_zip, "w") as archive:
        archive.writestr("../../outside.csv", "ANIO,MES\n2026,6\n")

    with pytest.raises(ValueError, match="Unsafe archive member path"):
        ingest_official_inei_files(
            source_paths=[evil_zip],
            output_parquet=tmp_path / "out.parquet",
        )


def test_ingest_official_inei_blocks_directory_escape(tmp_path: Path) -> None:
    allowed_dir = tmp_path / "allowed"
    allowed_dir.mkdir()
    outside_zip = tmp_path / "outside.zip"
    with zipfile.ZipFile(outside_zip, "w") as archive:
        archive.writestr("sample.csv", "ANIO,MES\n2026,6\n")

    with pytest.raises(ValueError, match="escapes allowed directory"):
        ingest_official_inei_files(
            source_paths=[outside_zip],
            output_parquet=tmp_path / "out.parquet",
            allowed_raw_dir=allowed_dir,
        )
