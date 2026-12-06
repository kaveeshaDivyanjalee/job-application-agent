"""
Learning-Search MCP Server  (custom, free web search - no API key)
=================================================================

Exposes one tool, `search_learning_resources`, which searches the web for FREE
courses / tutorials for a skill. It uses the `ddgs` package (DuckDuckGo and
other engines) which needs no API key and costs nothing.

Demo switch:
    SIMULATE_SEARCH_FAILURE=1  -> every call fails, so you can show the
                                  agent's retry + fallback behaviour live.
"""

from __future__ import annotations

import os

import logging

from mcp.server.fastmcp import FastMCP

logging.getLogger("ddgs").setLevel(logging.CRITICAL)  # hide per-engine noise; we handle failures ourselves

mcp = FastMCP("learning-search", log_level="WARNING")  # keep the terminal quiet

# Sites that are known to offer free learning material - used to rank results
FREE_LEARNING_DOMAINS = (
    "youtube.com", "freecodecamp.org", "learn.microsoft.com", "kaggle.com",
    "coursera.org", "edx.org", "khanacademy.org", "w3schools.com",
    "geeksforgeeks.org", "realpython.com", "huggingface.co", "docs.",
    "github.com", "deeplearning.ai", "developers.google.com", "langchain.com",
)


def _is_free_learning_site(url: str) -> bool:
    return any(d in url for d in FREE_LEARNING_DOMAINS)


@mcp.tool()
def search_learning_resources(skill: str, max_results: int = 3) -> list[dict]:
    """Search the web for free learning resources (courses, tutorials, docs) for a skill.

    Args:
        skill: the skill to learn, e.g. "Docker" or "LangGraph".
        max_results: how many resources to return (1-5).
    Returns:
        A list of {"title", "url", "snippet"} dictionaries.
    """
    if os.getenv("SIMULATE_SEARCH_FAILURE") == "1":
        raise ConnectionError("Simulated search outage (SIMULATE_SEARCH_FAILURE=1)")

    from ddgs import DDGS  # imported here so the server starts fast

    max_results = max(1, min(int(max_results), 5))
    query = f"{skill} free course tutorial for beginners"
    raw = DDGS().text(query, max_results=max_results * 4)  # over-fetch, then filter

    results = [
        {"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")[:200]}
        for r in raw
        if r.get("href")
    ]
    # Prefer well-known free learning sites, keep order otherwise
    results.sort(key=lambda r: not _is_free_learning_site(r["url"]))
    results = results[:max_results]

    if not results:
        # Raising makes the MCP client receive an error -> our agent retries / falls back
        raise LookupError(f"No search results for '{skill}'")
    return results


if __name__ == "__main__":
    mcp.run(transport="stdio")
