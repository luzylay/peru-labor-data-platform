"""Append-only structured audit logging for governed Text-to-SQL queries."""

import hashlib
import json
from collections.abc import Collection
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from text_to_sql.guardrails import (
    DEFAULT_MAX_QUERY_LENGTH,
    ValidationResult,
    validate_read_only_sql,
)


@dataclass(frozen=True)
class QueryAuditEvent:
    """Immutable audit record for a Text-to-SQL validation/execution attempt."""

    query_id: str
    timestamp_utc: str
    actor: str
    decision: str
    sql_sha256: str
    sql_text: str
    referenced_tables: list[str]
    reason: str | None = None
    row_count: int | None = None
    execution_ms: float | None = None


def append_query_audit_event(audit_log_path: Path, event: QueryAuditEvent) -> Path:
    """Append a single JSONL audit event to the Text-to-SQL audit trail."""
    audit_log_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")
    return audit_log_path


def validate_and_audit_sql(
    sql: str,
    audit_log_path: Path,
    actor: str = "anonymous",
    allowed_tables: Collection[str] | None = None,
    max_length: int = DEFAULT_MAX_QUERY_LENGTH,
) -> ValidationResult:
    """Validate a SQL query against guardrails and persist an immutable audit log entry."""
    result = validate_read_only_sql(
        sql=sql,
        allowed_tables=allowed_tables,
        max_length=max_length,
    )
    sql_hash = hashlib.sha256(sql.encode("utf-8")).hexdigest()
    event = QueryAuditEvent(
        query_id=str(uuid4()),
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        actor=actor,
        decision="ALLOW" if result.is_valid else "DENY",
        sql_sha256=sql_hash,
        sql_text=sql.strip(),
        referenced_tables=list(result.referenced_tables),
        reason=result.reason,
    )
    append_query_audit_event(audit_log_path, event)
    return result
