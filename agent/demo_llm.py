"""Offline DEMO model (LLM_PROVIDER=demo).

Not an AI model: it uses simple keyword rules so the whole app (API + web UI)
can run with no API key, no internet and no Ollama. Useful for UI work,
screenshots and tests. Real letters need ollama / gemini / groq.
"""

from __future__ import annotations

import re

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from agent.schemas import CandidateProfile, FactCheck, JobRequirements

# Skills the demo can recognise in an advert or a CV
VOCABULARY = [
    "Python", "SQL", "R", "Java", "JavaScript", "TypeScript", "Docker", "Kubernetes", "AWS", "Azure",
    "GCP", "Git", "REST APIs", "FastAPI", "Flask", "Django", "Pandas", "NumPy", "Scikit-learn",
    "TensorFlow", "PyTorch", "Machine Learning", "Deep Learning", "NLP", "Computer Vision", "LLMs",
    "RAG", "LangChain", "LangGraph", "Vector Search", "Power BI", "Tableau", "Spark", "Airflow",
    "Statistics", "Data Visualization", "MLOps", "Streamlit", "n8n",
]
NICE_MARKERS = ("nice to have", "a plus", "bonus", "advantage", "preferred")


def _find_skills(text: str) -> list[str]:
    found = []
    for skill in VOCABULARY:
        pattern = re.escape(skill.lower()).replace("\\ ", r"[\s-]")
        if re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", text.lower()):
            found.append(skill)
    return found


def _last_user_text(messages) -> str:
    return str(messages[-1].content) if messages else ""


def _parse_job(text: str) -> JobRequirements:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    first = lines[0] if lines else "the role"
    parts = re.split(r"\s+[—–|]\s+|\s+-\s+", first, maxsplit=1)
    title = parts[0].strip()[:80]
    company = re.sub(r"\s*\(.*$", "", parts[1]).strip() if len(parts) > 1 else "the company"
    must, nice, in_nice_section = [], [], False
    for ln in lines:
        if any(k in ln.lower() for k in NICE_MARKERS):
            in_nice_section = True          # e.g. a "Nice to have" heading: the lines after it are nice-to-have
        target = nice if in_nice_section else must
        for s in _find_skills(ln):
            if s not in must and s not in nice:
                target.append(s)
    return JobRequirements(job_title=title, company=company, must_have_skills=must,
                           nice_to_have_skills=nice, key_responsibilities=lines[1:4])


def _parse_cv(text: str) -> CandidateProfile:
    lines = [ln.strip("#*- ").strip() for ln in text.splitlines() if ln.strip()]
    name = lines[0] if lines else ""
    bullets = [ln for ln in lines if len(ln.split()) > 6][:3]
    return CandidateProfile(full_name=name, skills=_find_skills(text), experience_highlights=bullets)


class DemoLLM:
    def with_structured_output(self, schema):
        def answer(messages):
            text = _last_user_text(messages)
            if schema is JobRequirements:
                return _parse_job(text)
            if schema is CandidateProfile:
                return _parse_cv(text)
            if schema is FactCheck:
                return FactCheck(unsupported_claims=[])
            raise ValueError(f"Demo model cannot answer {schema.__name__}")
        return RunnableLambda(answer)

    async def ainvoke(self, messages, *args, **kwargs):
        text = _last_user_text(messages)
        get = lambda key: (re.search(rf"^{key}: (.*)$", text, re.M) or [None, ""])[1].strip()
        name = get("Name") or "the candidate"
        letter = (
            f"Dear Hiring Manager,\n\n"
            f"I am writing to apply for the {get('Title')} position at {get('Company')}.\n\n"
            f"My experience includes: {get('Experience') or 'the work described in my CV'}.\n\n"
            f"The skills from your advert that I can show in my CV are: {get('Matched skills (you MAY claim these)')}.\n\n"
            f"Thank you for your time and consideration.\n\nSincerely,\n{name}\n\n"
            f"[Demo mode letter. Set LLM_PROVIDER to ollama, gemini or groq for a real one.]"
        )
        return AIMessage(content=letter)
