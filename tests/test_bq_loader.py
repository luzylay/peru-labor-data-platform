"""Unit tests for the auditable direct-to-BigQuery Sandbox Parquet loader."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from ingestion.bq_loader import load_parquet_to_bigquery_sandbox


@dataclass
class _FakeField:
    name: str


class _FakeLoadJob:
    def result(self) -> None:
        return None


class _FakeTable:
    num_rows = 12
    schema = [_FakeField("record_id"), _FakeField("_source_sha256")]


class _FakeBQClient:
    def __init__(self) -> None:
        self.loaded_destination: str | None = None

    def load_table_from_file(self, file_obj: Any, destination: str, job_config: Any = None) -> Any:
        assert file_obj.read() == b"PAR1fake"
        self.loaded_destination = destination
        return _FakeLoadJob()

    def get_table(self, destination: str) -> _FakeTable:
        assert destination == self.loaded_destination
        return _FakeTable()


def test_load_parquet_to_bigquery_sandbox_audits_success(tmp_path: Path) -> None:
    parquet_file = tmp_path / "epen_bronze.parquet"
    parquet_file.write_bytes(b"PAR1fake")
    audit_log = tmp_path / "bq_audit.jsonl"
    fake_client = _FakeBQClient()

    dest = load_parquet_to_bigquery_sandbox(
        parquet_path=parquet_file,
        project_id="peru-labor-epen",
        dataset_id="epen_bronze",
        table_id="epen_raw",
        audit_log_path=audit_log,
        bq_client=fake_client,
    )

    assert dest == "peru-labor-epen.epen_bronze.epen_raw"
    records = [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 1
    assert records[0]["status"] == "SUCCESS"
    assert records[0]["row_count"] == 12
    assert records[0]["output_file"] == "peru-labor-epen.epen_bronze.epen_raw"
    assert len(records[0]["source_sha256"]) == 64


def test_load_parquet_to_bigquery_rejects_placeholder_project(tmp_path: Path) -> None:
    parquet_file = tmp_path / "epen_bronze.parquet"
    parquet_file.write_bytes(b"PAR1fake")

    with pytest.raises(ValueError, match="valid GCP project_id"):
        load_parquet_to_bigquery_sandbox(
            parquet_path=parquet_file,
            project_id="your-gcp-project-id",
            bq_client=_FakeBQClient(),
        )
