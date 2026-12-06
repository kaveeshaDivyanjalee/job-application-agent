"""Connect to our MCP servers and call their tools safely.

`MultiServerMCPClient` (from langchain-mcp-adapters) starts each MCP server as a
child process (stdio transport), asks it "which tools do you have?", and turns
every MCP tool into a normal LangChain tool object.

`call_tool_with_retry` adds the reliability layer:
    timeout  -> a hanging tool cannot freeze the agent
    retry    -> 3 attempts with exponential back-off (1s, 2s, 4s ...)
    clean    -> MCP results are converted to normal Python objects
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from agent.config import ROOT, settings


class ToolCallError(RuntimeError):
    """Raised when a tool still fails after all retries."""


def mcp_connections() -> dict[str, dict[str, Any]]:
    env = {**os.environ, "CV_DIR": str(settings.cv_dir), "OUTPUT_DIR": str(settings.output_dir)}
    python = sys.executable  # same Python (and virtual env) as the agent
    return {
        "career": {
            "transport": "stdio",
            "command": python,
            "args": [str(ROOT / "mcp_servers" / "career_server.py")],
            "env": env,
        },
        "learning_search": {
            "transport": "stdio",
            "command": python,
            "args": [str(ROOT / "mcp_servers" / "learning_search_server.py")],
            "env": env,
        },
    }


async def load_mcp_tools() -> dict[str, BaseTool]:
    """Start the MCP servers and return {tool_name: tool}."""
    # handle_tool_errors=False -> a failing tool RAISES, so our retry/fallback code can react.
    client = MultiServerMCPClient(mcp_connections(), handle_tool_errors=False)
    tools = await client.get_tools()
    return {t.name: t for t in tools}


def _to_python(result: Any) -> Any:
    """MCP tools return text/JSON content blocks. Turn them into Python values."""
    if isinstance(result, tuple):          # (content, artifact) format
        result = result[0]
    if isinstance(result, list):           # list of content blocks
        texts = [b.get("text", "") if isinstance(b, dict) else str(b) for b in result]
        parsed = [_maybe_json(t) for t in texts]
        return parsed[0] if len(parsed) == 1 else parsed
    if isinstance(result, str):
        return _maybe_json(result)
    return result


def _maybe_json(text: str) -> Any:
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


async def call_tool_with_retry(tool: BaseTool, args: dict[str, Any]) -> Any:
    """Call an MCP tool with timeout + retries. Raises ToolCallError at the end."""
    try:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(settings.tool_max_attempts),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception_type(Exception),
            reraise=True,
        ):
            with attempt:
                raw = await asyncio.wait_for(tool.ainvoke(args), timeout=settings.tool_timeout_s)
                return _to_python(raw)
    except Exception as exc:  # noqa: BLE001 - we want to wrap every failure
        raise ToolCallError(f"Tool '{tool.name}' failed after {settings.tool_max_attempts} attempts: {exc}") from exc
