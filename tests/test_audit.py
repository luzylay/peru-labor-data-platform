"""Unit tests for Text-to-SQL append-only query audit logging."""

import json
from pathlib import Path

from text_to_sql.audit import validate_and_audit_sql


def test_validate_and_audit_sql_records_allow_and_deny(tmp_path: Path) -> None:
    audit_file = tmp_path / "audit_queries.jsonl"
    allowlist = {"epen_gold.labor_kpis"}

    ok_res = validate_and_audit_sql(
        sql="SELECT region, AVG(income) FROM epen_gold.labor_kpis GROUP BY region;",
        audit_log_path=audit_file,
        actor="analyst@peru.gov.pe",
        allowed_tables=allowlist,
    )
    bad_res = validate_and_audit_sql(
        sql="DROP TABLE epen_gold.labor_kpis;",
        audit_log_path=audit_file,
        actor="unknown-user",
        allowed_tables=allowlist,
    )

    assert ok_res.is_valid is True
    assert bad_res.is_valid is False

    lines = audit_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2

    first = json.loads(lines[0])
    second = json.loads(lines[1])

    assert first["decision"] == "ALLOW"
    assert first["actor"] == "analyst@peru.gov.pe"
    assert first["referenced_tables"] == ["epen_gold.labor_kpis"]
    assert len(first["sql_sha256"]) == 64
    assert first["reason"] is None

    assert second["decision"] == "DENY"
    assert second["actor"] == "unknown-user"
    assert second["reason"] is not None
    assert len(second["sql_sha256"]) == 64
