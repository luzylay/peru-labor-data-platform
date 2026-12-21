"""Unit tests for auditable ingestion and fail-fast configuration."""

import json
from pathlib import Path

import pandas as pd
import pytest

from ingestion.config import Settings
from ingestion.epen_loader import load_epen_csv_to_parquet


def test_load_epen_csv_to_parquet_writes_lineage_and_audit(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    out_dir = tmp_path / "processed"
    raw_dir.mkdir()

    csv_file = raw_dir / "epen_sample.csv"
    csv_file.write_text("Region Name,Monthly-Income\nLima,2500\nCusco,1900\n", encoding="utf-8")

    parquet_file = out_dir / "epen_sample.parquet"
    audit_file = tmp_path / "audit" / "ingestion.jsonl"

    result_path = load_epen_csv_to_parquet(
        source_csv=csv_file,
        output_parquet=parquet_file,
        encoding="utf-8",
        audit_log_path=audit_file,
        allowed_raw_dir=raw_dir,
        allowed_output_dir=out_dir,
    )

    assert result_path.exists()
    df = pd.read_parquet(result_path)
    assert list(df.columns[:2]) == ["region_name", "monthly_income"]
    assert "_ingestion_run_id" in df.columns
    assert "_ingested_at_utc" in df.columns
    assert "_source_file" in df.columns
    assert "_source_sha256" in df.columns
    assert len(df["_source_sha256"].iloc[0]) == 64

    records = [json.loads(line) for line in audit_file.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 1
    assert records[0]["status"] == "SUCCESS"
    assert records[0]["row_count"] == 2
    assert records[0]["source_sha256"] == df["_source_sha256"].iloc[0]
    assert len(records[0]["output_sha256"]) == 64


def test_load_epen_blocks_path_traversal(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    outside_csv = tmp_path / "outside.csv"
    outside_csv.write_text("col\n1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="escapes allowed directory"):
        load_epen_csv_to_parquet(
            source_csv=outside_csv,
            output_parquet=tmp_path / "out.parquet",
            allowed_raw_dir=raw_dir,
        )


def test_load_epen_audits_failed_empty_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "empty.csv"
    csv_file.write_text("col_a,col_b\n", encoding="utf-8")
    audit_file = tmp_path / "ingestion.jsonl"

    with pytest.raises(ValueError, match="contains no data rows"):
        load_epen_csv_to_parquet(
            source_csv=csv_file,
            output_parquet=tmp_path / "empty.parquet",
            audit_log_path=audit_file,
        )

    records = [json.loads(line) for line in audit_file.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 1
    assert records[0]["status"] == "FAILED"
    assert "no data rows" in records[0]["error"]


def test_settings_gcp_mode_fails_fast_without_valid_ids() -> None:
    with pytest.raises(ValueError, match="GCP_PROJECT_ID"):
        Settings(
            _env_file=None,
            environment="gcp",
            gcp_project_id="your-gcp-project-id",
            gcs_bucket_name="valid-bucket",
        )
