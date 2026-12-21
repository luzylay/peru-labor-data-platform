"""Read-only SQL guardrails for the governed Text-to-SQL assistant."""

import re
from collections.abc import Collection
from dataclasses import dataclass

DEFAULT_MAX_QUERY_LENGTH = 4000

FORBIDDEN_KEYWORDS = (
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "MERGE",
    "REPLACE",
    "GRANT",
    "REVOKE",
    "EXEC",
    "EXECUTE",
    "CALL",
    "COPY",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "EXPORT",
    "IMPORT",
    "LOAD",
    "INSTALL",
    "SET",
    "VACUUM",
    "INTO",
)

FORBIDDEN_FUNCTIONS = (
    "read_csv",
    "read_csv_auto",
    "read_parquet",
    "read_json",
    "read_json_auto",
    "read_text",
    "read_blob",
    "glob",
    "http_get",
    "duckdb_secrets",
    "getenv",
)

FORBIDDEN_PATTERN = re.compile(
    r"\b(" + "|".join(FORBIDDEN_KEYWORDS) + r")\b",
    flags=re.IGNORECASE,
)

FORBIDDEN_FUNCTION_PATTERN = re.compile(
    r"\b(" + "|".join(FORBIDDEN_FUNCTIONS) + r")\s*\(",
    flags=re.IGNORECASE,
)

COMMENT_PATTERN = re.compile(r"(--[^\n]*|/\*[\s\S]*?\*/)")
LEADING_READ_ONLY_PATTERN = re.compile(r"^(SELECT|WITH)\b", flags=re.IGNORECASE)
CTE_NAME_PATTERN = re.compile(
    r"(?:\bWITH\b|,)\s*([a-zA-Z_][\w$]*)\s+AS\s*\(",
    flags=re.IGNORECASE,
)
TABLE_REF_PATTERN = re.compile(
    r"\b(?:FROM|JOIN)\s+([`\"a-zA-Z_][\w.`\"$-]*)",
    flags=re.IGNORECASE,
)


@dataclass(frozen=True)
class ValidationResult:
    """Result of validating a candidate SQL query."""

    is_valid: bool
    reason: str | None = None
    referenced_tables: tuple[str, ...] = ()


def extract_referenced_tables(cleaned_sql: str) -> tuple[str, ...]:
    """Extract normalized table identifiers referenced in FROM/JOIN clauses, excluding CTEs."""
    cte_names = {match.group(1).lower() for match in CTE_NAME_PATTERN.finditer(cleaned_sql)}
    tables: list[str] = []
    for match in TABLE_REF_PATTERN.finditer(cleaned_sql):
        raw_table = match.group(1).strip('`"').lower()
        if raw_table in cte_names or raw_table.startswith("("):
            continue
        if raw_table not in tables:
            tables.append(raw_table)
    return tuple(tables)


def validate_read_only_sql(
    sql: str,
    allowed_tables: Collection[str] | None = None,
    max_length: int = DEFAULT_MAX_QUERY_LENGTH,
) -> ValidationResult:
    """Ensure a candidate SQL query is a single read-only SELECT or WITH statement."""
    if not sql or not sql.strip():
        return ValidationResult(is_valid=False, reason="Query is empty.")

    if len(sql) > max_length:
        return ValidationResult(
            is_valid=False,
            reason=f"Query exceeds maximum allowed length of {max_length} characters.",
        )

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

    if not LEADING_READ_ONLY_PATTERN.match(stripped_trailing):
        return ValidationResult(
            is_valid=False,
            reason="Only SELECT or WITH (CTE) read-only queries are permitted.",
        )

    keyword_match = FORBIDDEN_PATTERN.search(stripped_trailing)
    if keyword_match:
        return ValidationResult(
            is_valid=False,
            reason=f"Forbidden SQL keyword detected: {keyword_match.group(1).upper()}",
        )

    func_match = FORBIDDEN_FUNCTION_PATTERN.search(stripped_trailing)
    if func_match:
        return ValidationResult(
            is_valid=False,
            reason=f"Forbidden SQL function detected: {func_match.group(1).lower()}",
        )

    referenced_tables = extract_referenced_tables(stripped_trailing)

    if allowed_tables is not None:
        normalized_allowlist = {table.strip('`"').lower() for table in allowed_tables}
        disallowed = [
            table for table in referenced_tables if table not in normalized_allowlist
        ]
        if disallowed:
            return ValidationResult(
                is_valid=False,
                reason=f"Access denied to non-allowlisted table(s): {', '.join(disallowed)}",
                referenced_tables=referenced_tables,
            )

    return ValidationResult(is_valid=True, referenced_tables=referenced_tables)
