"""Bounded, observable Agent Runtime with anti-context-rot memory and JSONL step tracing."""

import json
import time
from collections import deque
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from ingestion.audit import utc_now_iso
from text_to_sql.executor import SQLGuardrailError
from text_to_sql.tools import GovernedToolRegistry, ToolNotAllowedError

DEFAULT_MAX_STEPS = 3
ABSOLUTE_MAX_STEPS = 5
DEFAULT_MAX_HISTORY_TURNS = 5


class StepLimitExceededError(RuntimeError):
    """Raised when a workflow plan exceeds the configured max_steps budget."""


@dataclass(frozen=True)
class MemoryTurn:
    """Single bounded conversation turn stored in sliding-window memory."""

    timestamp_utc: str
    user_question: str
    assistant_summary: str


class BoundedConversationMemory:
    """Sliding-window conversation memory preventing unbounded prompt growth (context rot)."""

    def __init__(self, max_turns: int = DEFAULT_MAX_HISTORY_TURNS) -> None:
        if max_turns < 1:
            raise ValueError("max_turns must be at least 1.")
        self._max_turns = max_turns
        self._turns: deque[MemoryTurn] = deque(maxlen=max_turns)

    @property
    def max_turns(self) -> int:
        return self._max_turns

    def add_turn(self, user_question: str, assistant_summary: str) -> None:
        """Append a turn, automatically evicting the oldest turn if at capacity."""
        self._turns.append(
            MemoryTurn(
                timestamp_utc=utc_now_iso(),
                user_question=user_question.strip(),
                assistant_summary=assistant_summary.strip(),
            )
        )

    def get_turns(self) -> list[MemoryTurn]:
        """Return retained turns in chronological order."""
        return list(self._turns)

    def render_context(self) -> str:
        """Format retained turns into a compact memory block for prompt grounding."""
        if not self._turns:
            return "Conversation History: (empty)"
        lines = [f"Conversation History (last {len(self._turns)} of max {self._max_turns} turns):"]
        for idx, turn in enumerate(self._turns, start=1):
            lines.append(f"{idx}. Q: {turn.user_question} | A: {turn.assistant_summary}")
        return "\n".join(lines)


@dataclass(frozen=True)
class ToolCallRequest:
    """Single planned tool invocation step."""

    tool_name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class StepTrace:
    """Observability record for one executed or blocked tool step."""

    step_index: int
    tool_name: str
    decision: str
    latency_ms: float
    detail: str | None = None


@dataclass(frozen=True)
class AgentRunTrace:
    """Complete immutable trace of an agent run, suitable for JSONL observability."""

    trace_id: str
    timestamp_utc: str
    actor: str
    user_question: str
    status: str
    steps_executed: int
    max_steps: int
    steps: list[StepTrace]
    outputs: list[dict[str, Any]]


class GovernedAgentRuntime:
    """Executes bounded, allowlisted multi-step tool workflows with JSONL observability."""

    def __init__(
        self,
        registry: GovernedToolRegistry,
        trace_log_path: Path,
        max_steps: int = DEFAULT_MAX_STEPS,
        max_history_turns: int = DEFAULT_MAX_HISTORY_TURNS,
        actor: str = "governed-agent",
    ) -> None:
        if not (1 <= max_steps <= ABSOLUTE_MAX_STEPS):
            raise ValueError(f"max_steps must be between 1 and {ABSOLUTE_MAX_STEPS}.")
        self._registry = registry
        self._trace_log_path = trace_log_path
        self._max_steps = max_steps
        self._actor = actor
        self.memory = BoundedConversationMemory(max_turns=max_history_turns)

    def _persist_trace(self, trace: AgentRunTrace) -> None:
        self._trace_log_path.parent.mkdir(parents=True, exist_ok=True)
        # Persist lightweight trace without raw output rows to avoid PII/bloat in logs
        record = asdict(trace)
        record["output_count"] = len(trace.outputs)
        record.pop("outputs", None)
        with self._trace_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def execute_plan(
        self,
        user_question: str,
        plan: Sequence[ToolCallRequest],
    ) -> AgentRunTrace:
        """Execute a bounded sequence of allowlisted tool calls with full step tracing."""
        trace_id = str(uuid4())
        started_utc = utc_now_iso()
        step_traces: list[StepTrace] = []
        outputs: list[dict[str, Any]] = []

        if len(plan) > self._max_steps:
            trace = AgentRunTrace(
                trace_id=trace_id,
                timestamp_utc=started_utc,
                actor=self._actor,
                user_question=user_question.strip(),
                status="STEP_LIMIT_EXCEEDED",
                steps_executed=0,
                max_steps=self._max_steps,
                steps=[],
                outputs=[],
            )
            self._persist_trace(trace)
            raise StepLimitExceededError(
                f"Plan requested {len(plan)} steps, exceeding max_steps={self._max_steps}."
            )

        for idx, call in enumerate(plan, start=1):
            t0 = time.perf_counter()
            try:
                result = self._registry.invoke(call.tool_name, call.arguments)
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                step_traces.append(
                    StepTrace(
                        step_index=idx,
                        tool_name=call.tool_name,
                        decision="ALLOW",
                        latency_ms=latency_ms,
                    )
                )
                outputs.append(result)
            except (ToolNotAllowedError, SQLGuardrailError, ValidationError) as exc:
                latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                step_traces.append(
                    StepTrace(
                        step_index=idx,
                        tool_name=call.tool_name,
                        decision="DENY",
                        latency_ms=latency_ms,
                        detail=str(exc),
                    )
                )
                trace = AgentRunTrace(
                    trace_id=trace_id,
                    timestamp_utc=started_utc,
                    actor=self._actor,
                    user_question=user_question.strip(),
                    status="BLOCKED",
                    steps_executed=len(step_traces),
                    max_steps=self._max_steps,
                    steps=step_traces,
                    outputs=outputs,
                )
                self._persist_trace(trace)
                self.memory.add_turn(user_question, f"BLOCKED at step {idx} ({call.tool_name})")
                raise

        trace = AgentRunTrace(
            trace_id=trace_id,
            timestamp_utc=started_utc,
            actor=self._actor,
            user_question=user_question.strip(),
            status="COMPLETED",
            steps_executed=len(step_traces),
            max_steps=self._max_steps,
            steps=step_traces,
            outputs=outputs,
        )
        self._persist_trace(trace)
        self.memory.add_turn(
            user_question,
            f"COMPLETED in {len(step_traces)} step(s) using {[s.tool_name for s in step_traces]}",
        )
        return trace
