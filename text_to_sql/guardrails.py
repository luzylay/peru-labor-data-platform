"""Read-only SQL guardrails for the governed Text-to-SQL assistant."""

from dataclasses import dataclass
import re

FORBIDDEN_KEYWORDS = (
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "MERGE",
    "GRANT",
    "REVOKE",
    "EXEC",
    "EXECUTE",
    "CALL",
)

FORBIDDEN_PATTERN = re.compile(
    r"\b(" + "|".join(FORBIDDEN_KEYWORDS) + r")\b",
    flags=re.IGNORECASE,
)

COMMENT_PATTERN = re.compile(r"(--[^\n]*|/\*[\s\S]*?\*/)")


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating a candidate SQL query."""

    is_valid: bool
    reason: str | None = None


def validate_read_only_sql(sql: str) -> ValidationResult:
    """Ensure a candidate SQL query is a single read-only SELECT or WITH statement."""
    if not sql or not sql.strip():
        return ValidationResult(is_valid=False, reason="Query is empty.")

    cleaned = COMMENT_PATTERN.sub(" ", sql).strip()
    if not cleaned:
        return ValidationResult(is_valid=False, reason="Query contains only comments.")

    # Reject multiple SQL statements separated by semicolons
    stripped_trailing = cleaned.rstrip(";").strip()
    if ";" in stripped_trailing:
        return ValidationResult(
            is_valid=False,
            reason="Multiple SQL statements are not allowed.",
        )

    upper_sql = stripped_trailing.upper()
    if not (upper_sql.startswith("SELECT ") or upper_sql.startswith("WITH ")):
        return ValidationResult(
            is_valid=False,
            reason="Only SELECT or WITH (CTE) read-only queries are permitted.",
        )

    match = FORBIDDEN_PATTERN.search(stripped_trailing)
    if match:
        return ValidationResult(
            is_valid=False,
            reason=f"Forbidden SQL keyword detected: {match.group(1).upper()}",
        )

    return ValidationResult(is_valid=True)
