"""A fake LLM so tests run fast, free and offline (no Ollama needed)."""

from __future__ import annotations

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from agent.schemas import CandidateProfile, JobRequirements

FAKE_JOB = JobRequirements(
    job_title="Junior AI Engineer",
    company="NovaTech",
    must_have_skills=["Python", "SQL", "LangGraph", "Docker", "REST APIs", "Git"],
    nice_to_have_skills=["AWS", "FastAPI", "Langfuse"],
    key_responsibilities=["Build AI agents", "Deploy with Docker"],
)
FAKE_PROFILE = CandidateProfile(
    full_name="Kaveesha",
    skills=["Python", "SQL", "LangChain", "Git", "REST APIs", "n8n"],
    experience_highlights=["Built n8n AI agents at SLT"],
    projects=["Flood disaster response research"],
)


class FakeLLM:
    def __init__(self) -> None:
        self.letter_calls = 0

    def with_structured_output(self, schema):
        answers = {JobRequirements: FAKE_JOB, CandidateProfile: FAKE_PROFILE}
        return RunnableLambda(lambda _messages: answers[schema])

    async def ainvoke(self, messages, *args, **kwargs):
        self.letter_calls += 1
        text = f"Dear Hiring Manager,\nThis is draft number {self.letter_calls}.\nKaveesha"
        # Return content blocks like Gemini does, so the test proves we extract plain text
        return AIMessage(content=[{"type": "text", "text": text, "extras": {"signature": "abc123"}}])
