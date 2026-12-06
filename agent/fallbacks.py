"""Fallback learning resources, used when the web-search MCP tool fails.

These are search links on well-known FREE learning platforms. They always work,
even offline, so the user still gets a useful learning plan.
"""

from __future__ import annotations

from urllib.parse import quote_plus

from agent.schemas import LearningResource

FALLBACK_SITES = [
    ("YouTube tutorials", "https://www.youtube.com/results?search_query={q}+tutorial"),
    ("freeCodeCamp", "https://www.freecodecamp.org/news/search/?query={q}"),
    ("Microsoft Learn (free)", "https://learn.microsoft.com/en-us/search/?terms={q}"),
]


def fallback_resources(skill: str) -> list[LearningResource]:
    q = quote_plus(skill)
    return [
        LearningResource(
            title=f"{name}: {skill}",
            url=url.format(q=q),
            snippet="Fallback link (web search was unavailable).",
            source="fallback",
        )
        for name, url in FALLBACK_SITES
    ]
