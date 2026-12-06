"""Two levels of tracing.

1. Step log (always on, no setup): every node adds a record to state["steps"]
   with its name, status, duration and a short detail. We print it and save it
   as JSON, so you ALWAYS have a log of what the agent did.

2. Langfuse (optional, free): a full visual trace of every node, LLM call,
   prompt, token count and tool call. Turned on when LANGFUSE_* keys are set.
"""

from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from agent.config import settings


def step(name: str, started: float, status: str = "ok", detail: str = "") -> dict[str, Any]:
    """Create one step record. `started` = time.perf_counter() at node start."""
    return {
        "step": name,
        "status": status,  # ok | retried | fallback | error | waiting
        "duration_ms": round((time.perf_counter() - started) * 1000),
        "detail": detail[:300],
        "at": datetime.now().isoformat(timespec="seconds"),
    }


def langfuse_callbacks(session_id: str) -> list:
    """Return [CallbackHandler] if Langfuse keys exist, else []."""
    if not settings.langfuse_enabled:
        return []
    try:
        from langfuse.langchain import CallbackHandler

        return [CallbackHandler()]
    except Exception as exc:  # tracing must never break the app
        print(f"[tracing] Langfuse disabled: {exc}")
        return []


def run_config(thread_id: str) -> dict[str, Any]:
    """LangGraph config: thread id (for memory/resume) + tracing callbacks + metadata."""
    return {
        "configurable": {"thread_id": thread_id},
        "callbacks": langfuse_callbacks(thread_id),
        # Langfuse reads these metadata keys to group runs into a session
        "metadata": {"langfuse_session_id": thread_id, "langfuse_tags": ["job-agent"]},
        "run_name": "job-application-agent",
    }


def flush_langfuse() -> None:
    if settings.langfuse_enabled:
        try:
            from langfuse import get_client

            get_client().flush()
        except Exception:
            pass


def save_step_log(steps: list[dict], thread_id: str) -> Path:
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    path = settings.output_dir / f"trace_{thread_id}.json"
    path.write_text(json.dumps(steps, indent=2), encoding="utf-8")
    return path


def format_steps(steps: list[dict]) -> str:
    icons = {"ok": "OK ", "retried": "RTY", "fallback": "FBK", "error": "ERR", "waiting": "WAIT"}
    lines = [f"{'#':>2}  {'status':<5} {'step':<18} {'ms':>7}  detail"]
    for i, s in enumerate(steps, 1):
        lines.append(
            f"{i:>2}  {icons.get(s['status'], s['status']):<5} {s['step']:<18} {s['duration_ms']:>7}  {s['detail']}"
        )
    return "\n".join(lines)
