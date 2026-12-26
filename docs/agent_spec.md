# One-Page Agent Specification: Governed Peru Labor Assistant

## 1. Solution Ladder Justification (Why a Guided Workflow, Not an Open Autonomous Agent)

For public-sector and regulatory labor data (**INEI EPEN**), predictability, zero cost, and auditability outweigh open-ended autonomy. Following the **Solution Ladder** principle:
- **Chosen Pattern:** Bounded, code-guided workflow with strictly allowlisted read-only tools (`text_to_sql/agent_runtime.py` + `text_to_sql/tools.py`).
- **Rejected Pattern:** Unconstrained autonomous ReAct loops with arbitrary shell/database access (high risk of prompt injection, token-cost snowballing, and non-deterministic behavior).

## 2. Architecture & Control Flow

```mermaid
flowchart LR
    U["User Question"] --> M["Bounded Memory (Last N Turns, Anti-Context-Rot)"]
    M --> R["Governed Agent Runtime (max_steps <= 5, default 3)"]
    R --> T1["Tool 1: inspect_gold_schema (Read-Only)"]
    R --> T2["Tool 2: query_gold_marts (Guardrails + DuckDB Sandbox)"]
    R --> T3["Tool 3: simulate_formalization_policy (Gold What-If)"]
    R --> L["Append-Only Trace Log (logs/audit/agent_traces.jsonl)"]
```

## 3. Registered Tools (Least Privilege, Read-Only Only)

| Tool Name | Purpose | Input Contract (Pydantic) | Data Access Scope |
| :--- | :--- | :--- | :--- |
| `inspect_gold_schema` | Ground prompts with exact Gold table/column types. | `InspectSchemaInput()` | `epen_gold` metadata only (Bronze/Silver invisible). |
| `query_gold_marts` | Execute validated read-only SQL over Gold marts. | `QueryGoldInput(sql, max_rows)` | Allowlisted Gold tables only (`read_only=True`, `enable_external_access=False`). |
| `simulate_formalization_policy` | Run prescriptive What-If formalization scenarios. | `SimulatePolicyInput(target_formalization_rate)` | `mart_labor_kpis_age_group` only (`read_only=True`). |

## 4. Hard Safety Limits & Anti-Context-Rot Controls

| Control | Enforced Limit | Risk Mitigated |
| :--- | :--- | :--- |
| **Step Budget (`max_steps`)** | Default `3` (hard ceiling `5`) | Infinite agent loops and token-cost snowballing. |
| **Memory Window (`max_history_turns`)** | Default `5` turns (FIFO eviction) | Context degradation (*context rot*) and prompt bloat. |
| **Row Output Cap (`max_rows`)** | Default `500` (ceiling `10,000`) | Bulk data exfiltration and memory exhaustion. |
| **Query Length Cap (`max_length`)** | Default `4,000` characters | Prompt injection payload stuffing. |
| **Unregistered Tool Rejection** | Strict allowlist lookup | Unauthorized tool invocation or arbitrary code execution. |

## 5. Human-in-the-Loop (HITL) Boundaries

Actions that **always require human approval via Pull Request + CI**:
1. Adding or removing tables in `DEFAULT_GOLD_ALLOWLIST` (`text_to_sql/executor.py`).
2. Registering new tools in `GovernedToolRegistry` (`text_to_sql/tools.py`).
3. Deploying schema changes or IAM updates to BigQuery (`infra/gcp/`).

## 6. Observability & Audit Trail

Every runtime execution writes a structured JSONL trace (`logs/audit/agent_traces.jsonl`) containing:
- `trace_id`, `timestamp_utc`, `actor`, `steps_executed`, `max_steps`, `status` (`COMPLETED` / `BLOCKED` / `STEP_LIMIT_EXCEEDED`), and per-step records (`step_index`, `tool_name`, `decision`, `latency_ms`, `detail`).
