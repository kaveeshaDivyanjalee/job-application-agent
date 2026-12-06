"""Unit tests for the MCP server functions + one real MCP round-trip."""

import pytest

from mcp_servers import career_server as cs


def test_compare_skills_finds_matches_aliases_and_gaps():
    result = cs.compare_skills(
        required_skills=["Python", "ML", "Docker", "REST API"],
        candidate_skills=["python programming", "Machine Learning", "REST APIs"],
        nice_to_have_skills=["AWS"],
    )
    matched = {m["required"] for m in result["matched"]}
    assert matched == {"Python", "ML", "REST API"}
    assert result["missing_must_have"] == ["Docker"]
    assert result["missing_nice_to_have"] == ["AWS"]
    assert result["match_score"] == 60.0  # 0.8 * 3/4 + 0.2 * 0


def test_combined_skills_are_split():
    result = cs.compare_skills(
        required_skills=["AI/ML", "LangChain/LangGraph", "PyTorch or TensorFlow"],
        candidate_skills=["Machine Learning", "LangChain", "TensorFlow"],
    )
    assert result["missing_must_have"] == []


def test_aliases_and_plurals_match_as_written():
    result = cs.compare_skills(
        required_skills=["RAG", "LLMs", "PyTorch", "JSON"],
        candidate_skills=["RAG basics", "LLM agents", "TensorFlow"],
    )
    assert result["missing_must_have"] == ["PyTorch", "JSON"]


def test_read_cv_blocks_path_traversal():
    with pytest.raises(ValueError, match="Access denied"):
        cs.read_cv("../../etc/passwd")


def test_read_cv_reads_sample():
    assert "SLT" in cs.read_cv("sample_cv.md")


async def test_tools_work_through_real_mcp_protocol():
    from agent.mcp_tools import call_tool_with_retry, load_mcp_tools

    tools = await load_mcp_tools()
    assert {"read_cv", "compare_skills", "save_cover_letter", "search_learning_resources"} <= set(tools)
    files = await call_tool_with_retry(tools["list_cv_files"], {})
    assert "sample_cv.md" in (files if isinstance(files, list) else [files])
