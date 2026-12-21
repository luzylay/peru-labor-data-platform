"""Auditable direct-to-BigQuery Parquet loader (compatible with free BigQuery Sandbox)."""

from pathlib import Path
from typing import Any
from uuid import uuid4

from ingestion.audit import (
    IngestionAuditEvent,
    append_ingestion_audit_event,
    compute_file_sha256,
    utc_now_iso,
)
from ingestion.config import get_settings


def load_parquet_to_bigquery_sandbox(
    parquet_path: Path,
    project_id: str,
    dataset_id: str = "epen_bronze",
    table_id: str = "epen_raw",
    audit_log_path: Path | None = None,
    credentials_path: Path | None = None,
    bq_client: Any | None = None,
) -> str:
    """Load a local Bronze Parquet file directly into BigQuery without requiring GCS."""
    if not parquet_path.is_file():
        raise FileNotFoundError(f"Bronze Parquet file not found: {parquet_path}")
    if parquet_path.suffix.lower() != ".parquet":
        raise ValueError(f"Expected a .parquet file, got: {parquet_path.name}")
    if not project_id or project_id.startswith("your-"):
        raise ValueError("A valid GCP project_id is required to load into BigQuery.")

    run_id = str(uuid4())
    timestamp_utc = utc_now_iso()
    source_sha256 = compute_file_sha256(parquet_path)
    destination = f"{project_id}.{dataset_id}.{table_id}"

    try:
        if bq_client is None:
            from google.cloud import bigquery  # type: ignore[import-untyped]

            credentials = None
            if credentials_path is not None:
                if not credentials_path.is_file():
                    raise FileNotFoundError(f"GCP credentials file not found: {credentials_path}")
                from google.oauth2 import service_account  # type: ignore[import-untyped]

                credentials = service_account.Credentials.from_service_account_file(
                    str(credentials_path)
                )

            bq_client = bigquery.Client(project=project_id, credentials=credentials)
            job_config = bigquery.LoadJobConfig(
                source_format=bigquery.SourceFormat.PARQUET,
                write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            )
        else:
            job_config = None

        with parquet_path.open("rb") as handle:
            load_job = bq_client.load_table_from_file(
                handle,
                destination,
                job_config=job_config,
            )
        load_job.result()

        table = bq_client.get_table(destination)
        row_count = int(getattr(table, "num_rows", 0))
        columns = [field.name for field in getattr(table, "schema", [])]

        if audit_log_path is not None:
            append_ingestion_audit_event(
                audit_log_path,
                IngestionAuditEvent(
                    run_id=run_id,
                    timestamp_utc=timestamp_utc,
                    source_file=parquet_path.name,
                    source_sha256=source_sha256,
                    output_file=destination,
                    output_sha256=None,
                    row_count=row_count,
                    column_count=len(columns),
                    columns=columns,
                    status="SUCCESS",
                ),
            )
        return destination
    except Exception as exc:
        if audit_log_path is not None:
            append_ingestion_audit_event(
                audit_log_path,
                IngestionAuditEvent(
                    run_id=run_id,
                    timestamp_utc=timestamp_utc,
                    source_file=parquet_path.name,
                    source_sha256=source_sha256,
                    output_file=destination,
                    output_sha256=None,
                    row_count=0,
                    column_count=0,
                    columns=[],
                    status="FAILED",
                    error=str(exc),
                ),
            )
        raise


if __name__ == "__main__":
    settings = get_settings()
    if not settings.gcp_project_id:
        raise SystemExit("Set GCP_PROJECT_ID in .env before running BigQuery Sandbox upload.")
    bronze_parquet = settings.processed_data_dir / "epen_bronze.parquet"
    audit_log = settings.audit_log_dir / "bigquery_upload_audit.jsonl"
    dest = load_parquet_to_bigquery_sandbox(
        parquet_path=bronze_parquet,
        project_id=settings.gcp_project_id,
        dataset_id=settings.bq_dataset_bronze,
        table_id="epen_raw",
        audit_log_path=audit_log,
        credentials_path=settings.google_application_credentials,
    )
    print(f"Loaded Bronze Parquet to BigQuery Sandbox table: {dest}")
