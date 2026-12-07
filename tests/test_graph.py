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


async def test_fact_check_flags_claims_and_revise_fixes_them():
    llm = FakeLLM()
    runner = await AgentRunner.create(llm=llm)
    result = await runner.start(JOB, "sample_cv.md")

    # 1. The fact check ran BEFORE the human review and flagged the made-up claim
    names = [s["step"] for s in result.state["steps"]]
    assert names.index("draft_letter") < names.index("fact_check")
    req = result.review_request
    assert req["fact_checked"] is True
    assert [c["quote"] for c in req["unsupported_claims"]] == ["I used Docker at BrightPath"]

    # The writer is told today's date, so it knows which roles have already ended
    assert "TODAY'S DATE" in llm.letter_prompts[0]

    # 2. "Revise" with no typed feedback still sends the flagged claim to the writer
    result = await runner.resume({"action": "revise", "feedback": ""})
    assert "I used Docker at BrightPath" in llm.letter_prompts[-1]
    assert "Remove or correct" in llm.letter_prompts[-1]

    # 3. The new draft is checked again and is clean
    assert llm.fact_checks == 2
    assert result.review_request["unsupported_claims"] == []
    assert result.review_request["fact_checked"] is True


async def test_failed_fact_check_does_not_stop_the_agent(tmp_path):
    runner = await AgentRunner.create(llm=FakeLLM(fail_fact_check=True))
    result = await runner.start(JOB, "sample_cv.md")

    # The human still gets the draft, clearly marked as NOT checked
    assert result.waiting_for_human
    assert result.review_request["fact_checked"] is False
    check = [s for s in result.state["steps"] if s["step"] == "fact_check"][0]
    assert check["status"] == "fallback"

    result = await runner.resume({"action": "approve"})
    assert list(tmp_path.glob("*cover_letter*"))


async def test_revise_edits_the_draft_and_remembers_old_claims():
    llm = FakeLLM()
    runner = await AgentRunner.create(llm=llm)
    await runner.start(JOB, "sample_cv.md")
    assert "Write the cover letter now." in llm.letter_prompts[0]

    # Revision 1: the writer is told to EDIT the previous draft, not write a new one
    await runner.resume({"action": "revise", "feedback": ""})
    assert "REVISION MODE" in llm.letter_prompts[-1]
    assert "draft number 1" in llm.letter_prompts[-1]          # the previous draft is included
    assert "Return the full edited letter" in llm.letter_prompts[-1]

    # Revision 2: draft 2 was clean, but the claim fixed in round 1 is still forbidden
    await runner.resume({"action": "revise", "feedback": "shorter"})
    assert "removed from earlier drafts" in llm.letter_prompts[-1]
    assert "I used Docker at BrightPath" in llm.letter_prompts[-1]


async def test_revision_limit_keeps_the_letter_for_approval(tmp_path):
    runner = await AgentRunner.create(llm=FakeLLM())
    result = await runner.start(JOB, "sample_cv.md")
    for _ in range(3):                                         # use up all 3 revisions
        result = await runner.resume({"action": "revise", "feedback": "shorter"})
    assert result.review_request["revisions_left"] == 0
    last_draft = result.review_request["cover_letter"]

    # A 4th "revise" must NOT throw the letter away: same draft, still waiting
    result = await runner.resume({"action": "revise", "feedback": "again"})
    assert result.waiting_for_human
    assert result.review_request["cover_letter"] == last_draft
    assert not list(tmp_path.glob("*"))                        # nothing saved yet

    # The user can still edit and approve
    result = await runner.resume({"action": "approve", "edited_letter": "My own final letter"})
    saved = list(tmp_path.glob("*cover_letter*"))
    assert saved and saved[0].read_text(encoding="utf-8") == "My own final letter"
