"""End-to-end graph tests: fake LLM + REAL MCP servers.

Web search is forced to fail (SIMULATE_SEARCH_FAILURE=1) so we also prove the
retry -> fallback path works, and the test needs no internet.
"""

import pytest

from agent.runner import AgentRunner
from tests.fakes import FakeLLM

JOB = open("data/jobs/sample_job.txt", encoding="utf-8").read()


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMULATE_SEARCH_FAILURE", "1")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    import agent.mcp_tools as mt
    from agent.config import Settings

    fast = Settings(output_dir=tmp_path, tool_max_attempts=2)
    monkeypatch.setattr(mt, "settings", fast)
    import agent.tracing as tr
    monkeypatch.setattr(tr, "settings", fast)


async def test_pauses_for_human_then_saves_after_approval(tmp_path):
    runner = await AgentRunner.create(llm=FakeLLM())
    result = await runner.start(JOB, "sample_cv.md")

    # 1. The agent stops and waits - nothing saved yet
    assert result.waiting_for_human
    assert "draft number 1" in result.review_request["cover_letter"]
    # Gemini-style content blocks must become plain text (no list, no signature)
    assert result.review_request["cover_letter"].startswith("Dear Hiring Manager")
    assert "signature" not in result.review_request["cover_letter"]
    assert not list(tmp_path.glob("*cover_letter*"))

    # 2. Gaps found by the MCP compare_skills tool
    gaps = result.state["gaps"]
    assert "Docker" in gaps["missing_must_have"]
    assert "LangGraph" in gaps["missing_must_have"]  # CV says LangChain, not LangGraph

    # 3. Search failed -> fallback resources were used
    assert all(r["resources"][0]["source"] == "fallback" for r in result.state["resources"])

    # 4. Human asks for a revision, then approves
    result = await runner.resume({"action": "revise", "feedback": "shorter"})
    assert result.waiting_for_human and "draft number 2" in result.review_request["cover_letter"]
    result = await runner.resume({"action": "approve"})

    assert not result.waiting_for_human
    assert len(result.state["saved_files"]) == 2
    assert list(tmp_path.glob("*cover_letter*"))
    names = [s["step"] for s in result.state["steps"]]
    assert names.count("draft_letter") == 2 and names[-1] == "save_outputs"


async def test_reject_saves_only_report(tmp_path):
    runner = await AgentRunner.create(llm=FakeLLM())
    await runner.start(JOB, "sample_cv.md")
    result = await runner.resume({"action": "reject"})
    assert not list(tmp_path.glob("*cover_letter*"))
    assert list(tmp_path.glob("*report*"))


async def test_missing_cv_stops_safely():
    runner = await AgentRunner.create(llm=FakeLLM())
    result = await runner.start(JOB, "does_not_exist.pdf")
    assert not result.waiting_for_human
    assert "Could not read the CV" in result.state["error"]
    assert result.state["steps"][-1]["step"] == "handle_error"
