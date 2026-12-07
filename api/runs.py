"""Runs the agent in the background and streams its progress.

One graph is built when the API starts. Each run gets its own LangGraph
thread id, so many runs can exist side by side. While a run works, every step
is pushed to an event list. The web app listens to it live (Server-Sent Events)
and can reconnect at any time without missing events.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langgraph.types import Command

from agent.tracing import flush_langfuse, run_config, save_step_log
from api.store import RunStore

STOP_EVENTS = {"review", "done", "error"}  # a stream phase ends with one of these


def friendly_error(exc: Exception | str) -> str:
    """Turn common model errors into a message a visitor understands."""
    raw = exc if isinstance(exc, str) else f"{type(exc).__name__}: {exc}"
    low = raw.lower()
    if "429" in low or "resource_exhausted" in low or "quota" in low or "rate limit" in low:
        return "The free AI quota is used up for now. Please try again later, or tomorrow."
    if "api key" in low or "api_key" in low or "permission_denied" in low or "401" in low:
        return "The AI model rejected the API key. Check the key and LLM_PROVIDER in .env."
    if "connect" in low:
        return raw + " (Is Ollama running? Or check your API key and LLM_PROVIDER in .env.)"
    return raw


@dataclass
class Run:
    id: str
    cv_name: str
    status: str = "running"  # running | review | done | error
    events: list[dict[str, Any]] = field(default_factory=list)
    drafts: list[str] = field(default_factory=list)
    review: dict[str, Any] | None = None
    error: str | None = None
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task | None = None


class RunManager:
    def __init__(self, graph, store: RunStore, llm_label: str):
        self.graph = graph
        self.store = store
        self.llm_label = llm_label
        self.runs: dict[str, Run] = {}

    # ------------------------------------------------------------------ public
    def start(self, job_text: str, cv_name: str) -> Run:
        run = Run(id=uuid.uuid4().hex, cv_name=cv_name)  # 32 random characters: impossible to guess
        self.runs[run.id] = run
        self.store.create(run.id, self.llm_label, cv_name)
        inputs = {"job_text": job_text, "cv_filename": cv_name, "revision_count": 0, "steps": []}
        run.task = asyncio.create_task(self._drive(run, inputs))
        return run

    def decide(self, run: Run, decision: dict[str, Any]) -> None:
        run.status, run.review = "running", None
        run.task = asyncio.create_task(self._drive(run, Command(resume=decision)))

    @staticmethod
    def config(run_id: str):
        return run_config(run_id)

    async def view(self, run: Run) -> dict[str, Any]:
        """Everything the web app needs to draw the current screen."""
        state = dict((await self.graph.aget_state(run_config(run.id))).values)
        return {
            "id": run.id,
            "status": run.status,
            "error": run.error or state.get("error"),
            "cv_name": run.cv_name,
            "steps": state.get("steps", []),
            "job": state.get("job"),
            "gaps": state.get("gaps"),
            "resources": state.get("resources", []),
            "review": run.review,
            "drafts": run.drafts,
            "cover_letter": state.get("cover_letter"),
            "decision": state.get("review_action"),
            "saved_files": [Path(p).name for p in state.get("saved_files", [])],
            "event_count": len(run.events),
        }

    async def events(self, run: Run, after: int):
        """Yield events after index `after`, waiting for new ones, until a phase ends."""
        index = after + 1
        while True:
            while index < len(run.events):
                event = run.events[index]
                index += 1
                yield event
                if event["type"] in STOP_EVENTS:
                    return
            async with run.changed:
                try:
                    await asyncio.wait_for(run.changed.wait(), timeout=15)
                except asyncio.TimeoutError:
                    yield {"id": index - 1, "type": "ping", "data": {}}  # keeps the connection alive

    # ------------------------------------------------------------------ internal
    async def _emit(self, run: Run, kind: str, data: Any) -> None:
        run.events.append({"id": len(run.events), "type": kind, "data": data})
        async with run.changed:
            run.changed.notify_all()

    async def _drive(self, run: Run, payload: Any) -> None:
        config = run_config(run.id)
        try:
            async for chunk in self.graph.astream(payload, config, stream_mode="updates"):
                for node, update in chunk.items():
                    if node.startswith("__") or not isinstance(update, dict):
                        continue
                    for key in ("job", "gaps", "resources"):
                        if key in update:
                            await self._emit(run, key, update[key])
                    for s in update.get("steps", []):
                        await self._emit(run, "step", s)

            snapshot = await self.graph.aget_state(config)
            state = dict(snapshot.values)
            pending = [i for task in snapshot.tasks for i in task.interrupts]
            if pending:
                run.status, run.review = "review", pending[0].value
                letter = run.review["cover_letter"]
                if not run.drafts or run.drafts[-1] != letter:
                    run.drafts.append(letter)
                await self._emit(run, "review", {**run.review, "drafts": run.drafts})
            elif state.get("error") and not state.get("saved_files"):
                run.status, run.error = "error", friendly_error(state["error"])
                await self._emit(run, "error", {"message": run.error})
            else:
                run.status = "done"
                save_step_log(state.get("steps", []), run.id)
                await self._emit(run, "done", {"saved_files": [Path(p).name for p in state.get("saved_files", [])],
                                               "decision": state.get("review_action")})
            self.store.update_from_state(run.id, run.status, state)
        except Exception as exc:  # noqa: BLE001 - shown to the user, never crashes the server
            text = friendly_error(exc)
            run.status, run.error = "error", text
            await self._emit(run, "error", {"message": text})
            self.store.fail(run.id, text)
        finally:
            flush_langfuse()
