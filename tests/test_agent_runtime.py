"""Unit and security tests for the governed Agent Runtime, Tool Registry, and Memory."""

import json
from pathlib import Path

import duckdb
import pytest
from pydantic import ValidationError

from text_to_sql.agent_runtime import (
    BoundedConversationMemory,
    GovernedAgentRuntime,
    StepLimitExceededError,
    ToolCallRequest,
)
from text_to_sql.executor import SQLGuardrailError
from text_to_sql.tools import ToolNotAllowedError, build_default_tool_registry


def _create_gold_db(db_path: Path) -> Path:
    with duckdb.connect(str(db_path)) as conn:
        conn.execute(
            """
            CREATE TABLE mart_labor_kpis_region (
                survey_year BIGINT,
                survey_quarter BIGINT,
                region_name VARCHAR,
                informality_rate_pct NUMERIC,
                avg_monthly_income_pen NUMERIC
            );
            INSERT INTO mart_labor_kpis_region VALUES
                (2026, 2, 'Lima Metropolitana', 35.89, 2303.31);

            CREATE TABLE mart_labor_kpis_age_group (
                survey_year BIGINT,
                survey_quarter BIGINT,
                age_group VARCHAR,
                gender_code VARCHAR,
                weighted_pea_population NUMERIC,
                informality_rate_pct NUMERIC,
                unemployment_rate_pct NUMERIC,
                avg_monthly_income_pen NUMERIC
            );
            INSERT INTO mart_labor_kpis_age_group VALUES
                (2026, 2, '45+', 'F', 1200000.0, 46.96, 10.28, 2151.33),
                (2026, 2, '14-24', 'M', 400000.0, 33.73, 10.06, 1402.10);

            CREATE TABLE stg_epen_empleo (
                record_id VARCHAR,
                region_name VARCHAR
            );
            INSERT INTO stg_epen_empleo VALUES ('R1', 'Lima Metropolitana');
            """
        )
    return db_path


def test_agent_runtime_executes_3_step_gold_workflow_and_traces(tmp_path: Path) -> None:
    db_path = _create_gold_db(tmp_path / "gold.duckdb")
    sql_audit = tmp_path / "sql_audit.jsonl"
    trace_log = tmp_path / "agent_traces.jsonl"

    registry = build_default_tool_registry(
        duckdb_path=db_path,
        sql_audit_log_path=sql_audit,
        actor="analyst@peru.gov.pe",
    )
    runtime = GovernedAgentRuntime(
        registry=registry,
        trace_log_path=trace_log,
        max_steps=3,
        max_history_turns=3,
        actor="analyst@peru.gov.pe",
    )

    plan = [
        ToolCallRequest("inspect_gold_schema", {}),
        ToolCallRequest(
            "query_gold_marts",
            {"sql": "SELECT region_name, informality_rate_pct FROM mart_labor_kpis_region;"},
        ),
        ToolCallRequest(
            "simulate_formalization_policy",
            {"target_formalization_rate": 0.15},
        ),
    ]

    trace = runtime.execute_plan("Analyze informality and top formalization lever", plan)

    assert trace.status == "COMPLETED"
    assert trace.steps_executed == 3
    assert len(trace.outputs) == 3
    assert "stg_epen_empleo" not in trace.outputs[0]["tables"]
    assert trace.outputs[1]["row_count"] == 1
    assert trace.outputs[2]["recommended_top_lever"] == "45+ (F)"
    assert len(runtime.memory.get_turns()) == 1

    saved_traces = [json.loads(line) for line in trace_log.read_text(encoding="utf-8").splitlines()]
    assert len(saved_traces) == 1
    assert saved_traces[0]["status"] == "COMPLETED"
    assert "outputs" not in saved_traces[0]


def test_agent_runtime_blocks_unregistered_tool_and_logs_deny(tmp_path: Path) -> None:
    db_path = _create_gold_db(tmp_path / "gold.duckdb")
    trace_log = tmp_path / "agent_traces.jsonl"
    registry = build_default_tool_registry(db_path, tmp_path / "sql.jsonl")
    runtime = GovernedAgentRuntime(registry=registry, trace_log_path=trace_log)

    with pytest.raises(ToolNotAllowedError, match="shell_exec"):
        runtime.execute_plan(
            "Run shell command",
            [ToolCallRequest("shell_exec", {"cmd": "whoami"})],
        )

    saved = json.loads(trace_log.read_text(encoding="utf-8").strip())
    assert saved["status"] == "BLOCKED"
    assert saved["steps"][0]["decision"] == "DENY"


def test_agent_runtime_blocks_silver_access_and_extra_injected_args(tmp_path: Path) -> None:
    db_path = _create_gold_db(tmp_path / "gold.duckdb")
    trace_log = tmp_path / "agent_traces.jsonl"
    registry = build_default_tool_registry(db_path, tmp_path / "sql.jsonl")
    runtime = GovernedAgentRuntime(registry=registry, trace_log_path=trace_log)

    with pytest.raises(SQLGuardrailError, match="stg_epen_empleo"):
        runtime.execute_plan(
            "Leak Silver records",
            [ToolCallRequest("query_gold_marts", {"sql": "SELECT * FROM stg_epen_empleo;"})],
        )

    with pytest.raises(ValidationError):
        runtime.execute_plan(
            "Inject unexpected field",
            [ToolCallRequest("inspect_gold_schema", {"unexpected_param": "malicious"})],
        )


def test_agent_runtime_enforces_max_steps_budget(tmp_path: Path) -> None:
    db_path = _create_gold_db(tmp_path / "gold.duckdb")
    trace_log = tmp_path / "agent_traces.jsonl"
    registry = build_default_tool_registry(db_path, tmp_path / "sql.jsonl")
    runtime = GovernedAgentRuntime(registry=registry, trace_log_path=trace_log, max_steps=2)

    too_long = [
        ToolCallRequest("inspect_gold_schema", {}),
        ToolCallRequest("inspect_gold_schema", {}),
        ToolCallRequest("inspect_gold_schema", {}),
    ]
    with pytest.raises(StepLimitExceededError, match="exceeding max_steps=2"):
        runtime.execute_plan("Loop forever", too_long)

    saved = json.loads(trace_log.read_text(encoding="utf-8").strip())
    assert saved["status"] == "STEP_LIMIT_EXCEEDED"


def test_bounded_conversation_memory_evicts_oldest_turns() -> None:
    memory = BoundedConversationMemory(max_turns=2)
    memory.add_turn("Q1", "A1")
    memory.add_turn("Q2", "A2")
    memory.add_turn("Q3", "A3")

    turns = memory.get_turns()
    assert [t.user_question for t in turns] == ["Q2", "Q3"]
    context = memory.render_context()
    assert "Q1" not in context
    assert "Q3" in context
