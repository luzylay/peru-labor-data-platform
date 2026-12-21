"""Append-only structured audit logging and cryptographic hashing for ingestion runs."""

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass(frozen=True)
class IngestionAuditEvent:
    """Immutable audit record for a single Bronze ingestion execution."""

    run_id: str
    timestamp_utc: str
    source_file: str
    source_sha256: str
    output_file: str
    output_sha256: str | None
    row_count: int
    column_count: int
    columns: list[str]
    status: str
    error: str | None = None


def compute_file_sha256(file_path: Path, chunk_size: int = 65536) -> str:
    """Compute the SHA-256 hex digest of a file in streaming chunks."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def append_ingestion_audit_event(audit_log_path: Path, event: IngestionAuditEvent) -> Path:
    """Append a single JSONL audit event to the ingestion audit trail."""
    audit_log_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")
    return audit_log_path


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()
