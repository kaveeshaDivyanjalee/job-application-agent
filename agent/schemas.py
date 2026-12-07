"""Pydantic models = the "contracts" for every piece of structured data.

The LLM is forced to answer in these shapes (structured output), and Pydantic
validates the answer. If the LLM returns something broken we find out at once,
instead of a crash three steps later.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


def _clean_list(values: list[str]) -> list[str]:
    """Strip blanks and duplicates (case-insensitive) but keep order."""
    seen, out = set(), []
    for v in values or []:
        v = (v or "").strip()
        if v and v.lower() not in seen:
            seen.add(v.lower())
            out.append(v)
    return out


class JobRequirements(BaseModel):
    """What the job advert asks for."""

    job_title: str = Field(description="The job title, e.g. 'Junior AI Engineer'")
    company: str = Field(
        description="The hiring company's name exactly as written in the advert, e.g. 'NovaTech Solutions'. "
                    "Write 'the company' ONLY if no company name appears anywhere."
    )
    must_have_skills: list[str] = Field(
        description="Required technical skills/tools, each as a SHORT name (1-3 words), e.g. 'Python', 'Docker'"
    )
    nice_to_have_skills: list[str] = Field(
        default_factory=list, description="Optional / 'is a plus' skills, short names"
    )
    key_responsibilities: list[str] = Field(
        default_factory=list, description="Up to 5 main duties, one short sentence each"
    )

    @field_validator("must_have_skills", "nice_to_have_skills", "key_responsibilities")
    @classmethod
    def clean_lists(cls, v: list[str]) -> list[str]:
        return _clean_list(v)


class CandidateProfile(BaseModel):
    """What the CV says about the candidate."""

    full_name: str = Field(description="The candidate's full name, usually the first line or heading of the CV")
    skills: list[str] = Field(description="Every technical skill, tool, language and framework in the CV, short names")
    experience_highlights: list[str] = Field(
        default_factory=list, description="Up to 5 strongest experiences/achievements, one sentence each"
    )
    projects: list[str] = Field(default_factory=list, description="Project names with a few words each")

    @field_validator("skills", "experience_highlights", "projects")
    @classmethod
    def clean_lists(cls, v: list[str]) -> list[str]:
        return _clean_list(v)


class SkillMatch(BaseModel):
    required: str
    evidence: str


class GapReport(BaseModel):
    """Output of the compare_skills MCP tool."""

    matched: list[SkillMatch] = Field(default_factory=list)
    missing_must_have: list[str] = Field(default_factory=list)
    missing_nice_to_have: list[str] = Field(default_factory=list)
    match_score: float = 0.0


class LearningResource(BaseModel):
    title: str
    url: str
    snippet: str = ""
    source: Literal["web_search", "fallback"] = "web_search"


class SkillResources(BaseModel):
    skill: str
    resources: list[LearningResource]


class UnsupportedClaim(BaseModel):
    """One sentence part of the letter that the CV does not back up."""

    quote: str = Field(description="The exact words from the letter, at most 15 words")
    reason: str = Field(description="One short sentence: what the CV actually says, or that it says nothing about this")


class FactCheck(BaseModel):
    """Result of checking the cover letter against the CV text."""

    unsupported_claims: list[UnsupportedClaim] = Field(
        default_factory=list,
        description="Claims about the candidate that the CV does not support. Empty list if every claim is supported.",
    )


class ReviewDecision(BaseModel):
    """What the human sends back when the agent pauses for approval."""

    action: Literal["approve", "revise", "reject"]
    feedback: str = ""                 # used with "revise"
    edited_letter: str | None = None   # optional: human edited the text directly before approving
