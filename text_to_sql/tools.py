"""Typed Pydantic Tool Registry for the governed Peru Labor AI assistant."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from analytics.prescriptive_simulator import (
    fetch_latest_occupied_cohorts,
    simulate_formalization_scenarios,
)
from text_to_sql.executor import (
    ABSOLUTE_MAX_ROWS,
    DEFAULT_MAX_ROWS,
    execute_governed_sql,
)
from text_to_sql.schema_catalog import (
    load_gold_schema_catalog,
    render_schema_prompt_context,
)


class InspectSchemaInput(BaseModel):
    """Input contract for inspecting allowlisted Gold schemas."""

    model_config = ConfigDict(extra="forbid")


class QueryGoldInput(BaseModel):
    """Input contract for executing a read-only SQL query over Gold marts."""

    model_config = ConfigDict(extra="forbid")

    sql: str = Field(min_length=1, max_length=4000)
    max_rows: int = Field(default=DEFAULT_MAX_ROWS, ge=1, le=ABSOLUTE_MAX_ROWS)


class SimulatePolicyInput(BaseModel):
    """Input contract for running a prescriptive What-If formalization simulation."""

    model_config = ConfigDict(extra="forbid")

    target_formalization_rate: float = Field(default=0.15, gt=0.0, le=1.0)


@dataclass(frozen=True)
class ToolDefinition:
    """Immutable metadata and handler binding for a governed read-only tool."""

    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[[BaseModel], dict[str, Any]]
    read_only: bool = True


class ToolNotAllowedError(PermissionError):
    """Raised when an agent attempts to invoke a tool outside the allowlisted registry."""


class GovernedToolRegistry:
    """Explicit allowlist registry of validated, read-only analytical tools."""

    def __init__(self, tools: dict[str, ToolDefinition]) -> None:
        self._tools = dict(tools)

    def list_tool_names(self) -> list[str]:
        """Return sorted names of all registered tools."""
        return sorted(self._tools.keys())

    def describe_tools(self) -> list[dict[str, Any]]:
        """Return JSON-serializable tool specifications for LLM/MCP grounding."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "read_only": tool.read_only,
                "input_schema": tool.input_model.model_json_schema(),
            }
            for tool in self._tools.values()
        ]

    def invoke(self, tool_name: str, raw_arguments: dict[str, Any]) -> dict[str, Any]:
        """Validate tool existence and Pydantic input contract before execution."""
        if tool_name not in self._tools:
            raise ToolNotAllowedError(f"Tool '{tool_name}' is not registered in the allowlist.")

        tool = self._tools[tool_name]
        validated_args = tool.input_model.model_validate(raw_arguments)
        return tool.handler(validated_args)


def build_default_tool_registry(
    duckdb_path: Path,
    sql_audit_log_path: Path,
    actor: str = "governed-agent",
) -> GovernedToolRegistry:
    """Construct the standard 3-tool read-only Gold registry."""

    def _inspect_schema(_: BaseModel) -> dict[str, Any]:
        schemas = load_gold_schema_catalog(duckdb_path)
        return {
            "tables": [table.table_name for table in schemas],
            "prompt_context": render_schema_prompt_context(schemas),
        }

    def _query_gold(args: BaseModel) -> dict[str, Any]:
        typed = QueryGoldInput.model_validate(args.model_dump())
        result = execute_governed_sql(
            sql=typed.sql,
            duckdb_path=duckdb_path,
            audit_log_path=sql_audit_log_path,
            actor=actor,
            max_rows=typed.max_rows,
        )
        return {
            "query_id": result.query_id,
            "row_count": result.row_count,
            "execution_ms": result.execution_ms,
            "referenced_tables": list(result.referenced_tables),
            "rows": result.dataframe.to_dict(orient="records"),
        }

    def _simulate_policy(args: BaseModel) -> dict[str, Any]:
        typed = SimulatePolicyInput.model_validate(args.model_dump())
        cohorts_df = fetch_latest_occupied_cohorts(duckdb_path)
        report = simulate_formalization_scenarios(
            cohorts_df=cohorts_df,
            target_formalization_rate=typed.target_formalization_rate,
        )
        top = report.scenarios[0]
        return {
            "period": report.period,
            "baseline_city_informality_pct": report.baseline_city_informality_pct,
            "recommended_top_lever": report.recommended_top_lever,
            "top_lever_workers_formalized": top.estimated_workers_formalized,
            "top_lever_reduction_pp": top.city_informality_reduction_pp,
            "scenarios_evaluated": len(report.scenarios),
        }

    return GovernedToolRegistry(
        {
            "inspect_gold_schema": ToolDefinition(
                name="inspect_gold_schema",
                description="Inspect allowlisted Gold mart schemas in read-only mode.",
                input_model=InspectSchemaInput,
                handler=_inspect_schema,
            ),
            "query_gold_marts": ToolDefinition(
                name="query_gold_marts",
                description="Execute a validated, read-only SQL query over Gold marts.",
                input_model=QueryGoldInput,
                handler=_query_gold,
            ),
            "simulate_formalization_policy": ToolDefinition(
                name="simulate_formalization_policy",
                description="Simulate targeted formalization impact across demographic cohorts.",
                input_model=SimulatePolicyInput,
                handler=_simulate_policy,
            ),
        }
    )
