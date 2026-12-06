"""Small helper used by both the CLI and the Streamlit UI.

    runner = await AgentRunner.create()
    result = await runner.start(job_text, cv_filename)   # runs until the human-review pause
    result = await runner.resume({"action": "approve"})   # continues after your decision
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent.graph import build_graph
from agent.llm import get_llm
from agent.mcp_tools import load_mcp_tools
from agent.tracing import flush_langfuse, run_config, save_step_log


@dataclass
class RunResult:
    state: dict[str, Any]
    waiting_for_human: bool
    review_request: dict[str, Any] | None = None


@dataclass
class AgentRunner:
    graph: Any
    thread_id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    @classmethod
    async def create(cls, llm=None, tools=None, checkpointer=None) -> "AgentRunner":
        tools = tools or await load_mcp_tools()
        return cls(graph=build_graph(llm or get_llm(), tools, checkpointer or InMemorySaver()))

    @property
    def config(self) -> dict[str, Any]:
        return run_config(self.thread_id)

    async def start(self, job_text: str, cv_filename: str | None = None) -> RunResult:
        inputs = {"job_text": job_text, "cv_filename": cv_filename or "", "revision_count": 0, "steps": []}
        return await self._run(inputs)

    async def resume(self, decision: dict[str, Any]) -> RunResult:
        return await self._run(Command(resume=decision))

    async def _run(self, payload: Any) -> RunResult:
        try:
            await self.graph.ainvoke(payload, self.config)
        finally:
            flush_langfuse()
        snapshot = await self.graph.aget_state(self.config)
        state = dict(snapshot.values)
        pending = [i for task in snapshot.tasks for i in task.interrupts]
        if pending:
            return RunResult(state, True, pending[0].value)
        save_step_log(state.get("steps", []), self.thread_id)
        return RunResult(state, False)
