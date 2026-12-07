"""A fake LLM so tests run fast, free and offline (no Ollama or API key needed)."""

from __future__ import annotations

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from agent.schemas import CandidateProfile, FactCheck, JobRequirements, UnsupportedClaim

FAKE_JOB = JobRequirements(
    job_title="Junior AI Engineer",
    company="NovaTech",
    must_have_skills=["Python", "SQL", "LangGraph", "Docker", "REST APIs", "Git"],
    nice_to_have_skills=["AWS", "FastAPI", "Langfuse"],
    key_responsibilities=["Build AI agents", "Deploy with Docker"],
)
FAKE_PROFILE = CandidateProfile(
    full_name="Alex Fernando",
    skills=["Python", "SQL", "LangChain", "Git", "REST APIs", "n8n"],
    experience_highlights=["Built a LangChain assistant at BrightPath Analytics"],
    projects=["Document Q&A chatbot (RAG)"],
)
# What the fake fact-checker reports for the FIRST draft only
FAKE_CLAIM = UnsupportedClaim(
    quote="I used Docker at BrightPath",
    reason="The CV does not mention Docker.",
)


class FakeLLM:
    """Pretend model.

    - Job / CV parsing: always returns the fixed objects above.
    - Fact check: flags one made-up claim in draft 1, nothing after a revision.
    - Letter writing: returns "draft number N" in Gemini's content-block format.
    - fail_fact_check=True makes the fact check crash, to test the fallback.
    """

    def __init__(self, fail_fact_check: bool = False) -> None:
        self.letter_calls = 0
        self.fact_checks = 0
        self.fail_fact_check = fail_fact_check
        self.letter_prompts: list[str] = []  # what the writer was asked, for the tests to inspect

    def _fact_check(self, _messages) -> FactCheck:
        self.fact_checks += 1
        if self.fail_fact_check:
            raise ConnectionError("Simulated fact-check outage")
        return FactCheck(unsupported_claims=[FAKE_CLAIM] if self.letter_calls == 1 else [])

    def with_structured_output(self, schema):
        if schema is FactCheck:
            return RunnableLambda(self._fact_check)
        answers = {JobRequirements: FAKE_JOB, CandidateProfile: FAKE_PROFILE}
        return RunnableLambda(lambda _messages: answers[schema])

    async def ainvoke(self, messages, *args, **kwargs):
        self.letter_calls += 1
        self.letter_prompts.append(str(messages[-1].content))
        text = f"Dear Hiring Manager,\nThis is draft number {self.letter_calls}.\nAlex Fernando"
        # Return content blocks like Gemini does, so the test proves we extract plain text
        return AIMessage(content=[{"type": "text", "text": text, "extras": {"signature": "abc123"}}])
