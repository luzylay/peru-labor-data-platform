"""Gold-only schema grounding catalog for the governed Text-to-SQL assistant."""

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

import duckdb

from text_to_sql.executor import DEFAULT_GOLD_ALLOWLIST


@dataclass(frozen=True)
class ColumnSchema:
    """Column name and SQL data type metadata."""

    name: str
    data_type: str


@dataclass(frozen=True)
class TableSchema:
    """Allowlisted Gold table schema definition."""

    table_name: str
    columns: tuple[ColumnSchema, ...]


def _normalize_table_names(allowed_tables: Collection[str]) -> list[str]:
    """Deduplicate allowlisted table names stripping optional 'main.' prefix."""
    normalized: list[str] = []
    for raw in allowed_tables:
        cleaned = raw.strip('`"').lower()
        short_name = cleaned.split(".")[-1]
        if short_name not in normalized:
            normalized.append(short_name)
    return sorted(normalized)


def load_gold_schema_catalog(
    duckdb_path: Path,
    allowed_tables: Collection[str] = DEFAULT_GOLD_ALLOWLIST,
) -> tuple[TableSchema, ...]:
    """Inspect ONLY allowlisted Gold tables from DuckDB in sandboxed read-only mode."""
    if not duckdb_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {duckdb_path}")

    target_tables = _normalize_table_names(allowed_tables)
    schemas: list[TableSchema] = []

    with duckdb.connect(
        str(duckdb_path),
        read_only=True,
        config={"enable_external_access": False},
    ) as conn:
        for table_name in target_tables:
            rows = conn.execute(
                """
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = 'main'
                  AND lower(table_name) = ?
                ORDER BY ordinal_position
                """,
                [table_name],
            ).fetchall()
            if rows:
                cols = tuple(ColumnSchema(name=row[0], data_type=row[1]) for row in rows)
                schemas.append(TableSchema(table_name=table_name, columns=cols))

    return tuple(schemas)


def render_schema_prompt_context(schemas: Collection[TableSchema]) -> str:
    """Format allowlisted Gold schemas into a grounded prompt block with 4-step SQL guidance."""
    lines = ["Allowed Gold Tables (read-only):"]
    for table in schemas:
        col_list = ", ".join(f"{col.name} ({col.data_type})" for col in table.columns)
        lines.append(f"- {table.table_name}: {col_list}")
    lines.extend(
        [
            "",
            "Analytical SQL Workflow (Filter -> Join -> Aggregate -> Order/Limit):",
            "1. Filter: Scope by survey_year, survey_quarter, region_name, gender_code, age_group.",
            "2. Join: Only join across the allowlisted Gold marts above when needed.",
            "3. Aggregate: Prefer pre-computed weighted KPIs or valid weighted averages.",
            "4. Order/Limit: Rank Top N segments clearly and keep results concise.",
        ]
    )
    return "\n".join(lines)
