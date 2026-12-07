r"""
The LangGraph agent
===================

    START
      |
    parse_job ──(error)──────────────────────────┐
      |                                          |
    read_cv  ──(error)───────────────────────────┤   tool 1: read_cv (MCP)
      |                                          |
    extract_profile                              |
      |                                          |
    analyze_gaps ──(error)───────────────────────┤   tool 2: compare_skills (MCP)
      |                                          |
    find_resources                               |   tool 3: search (MCP) + fallback
      |                                          |
    draft_letter  <──────────┐                   |
      |                      | revise            |
    fact_check  (LLM checks the letter against the CV)
      |                      |                   |
    human_review ─(interrupt: waits for you)     |
      |   approve       \  reject                |
    save_outputs     save_report_only        handle_error
      |                    |                     |
     END                  END                   END

Design choice: a fixed workflow graph (not a free "ReAct" loop). The order of
steps is known, so we code it explicitly. The LLM is used only where it adds
value (understanding text, writing). This is more reliable with small local
models, cheaper, easier to test and easier to trace.
"""

from __future__ import annotations

import asyncio
from datetime import date
import operator
import time
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, interrupt
from pydantic import BaseModel, ValidationError

from agent import prompts
from agent.config import settings
from agent.fallbacks import fallback_resources
from agent.mcp_tools import ToolCallError, call_tool_with_retry
from agent.schemas import (
    CandidateProfile,
    FactCheck,
    GapReport,
    JobRequirements,
    LearningResource,
    ReviewDecision,
    SkillResources,
)
from agent.tracing import step


# ---------------------------------------------------------------------------
# State: the shared "notebook" that every node reads from and writes to
# ---------------------------------------------------------------------------
class AgentState(TypedDict, total=False):
    # inputs
    job_text: str
    cv_filename: str
    # produced by nodes
    job: dict
    cv_text: str
    profile: dict
    gaps: dict
    resources: list[dict]
    cover_letter: str
    fact_check_result: dict   # {"checked": bool, "claims": [{"quote", "reason"}]}
    flagged_history: list[dict]  # every claim flagged so far, so old mistakes are not repeated
    review_action: str
    review_feedback: str
    revision_count: int
    saved_files: list[str]
    error: str
    # step log: `operator.add` means each node's list is APPENDED, not replaced
    steps: Annotated[list[dict], operator.add]


# ---------------------------------------------------------------------------
# Structured output with one self-correction attempt
# ---------------------------------------------------------------------------
async def ask_structured(llm: BaseChatModel, schema: type[BaseModel], system: str, user: str) -> BaseModel:
    """Ask the LLM for an object of type `schema` (Pydantic).

    If the answer is invalid, we show the LLM its own error and ask again once.
    (Small local models sometimes miss a field - this fixes most cases.)
    """
    structured = llm.with_structured_output(schema)
    messages = [SystemMessage(system), HumanMessage(user)]
    try:
        result = await structured.ainvoke(messages)
        return result if isinstance(result, schema) else schema.model_validate(result)
    except (ValidationError, ValueError, TypeError) as exc:
        messages.append(
            HumanMessage(f"Your previous answer was invalid: {exc}. Return ONLY valid data for the schema.")
        )
        result = await structured.ainvoke(messages)
        return result if isinstance(result, schema) else schema.model_validate(result)


# LLM nodes: retry the whole node on connection problems (e.g. Ollama restarting)
LLM_RETRY = RetryPolicy(max_attempts=3, initial_interval=2.0, backoff_factor=2.0)


def build_report(state: AgentState) -> str:
    """Markdown report: match score, gaps and learning plan."""
    job, gaps = state.get("job", {}), state.get("gaps", {})
    lines = [
        f"# Application report: {job.get('job_title', '')} at {job.get('company', '')}",
        "",
        f"**Match score:** {gaps.get('match_score', 0)} / 100",
        "",
        "## Matched skills",
        *[f"- {m['required']}  (CV evidence: {m['evidence']})" for m in gaps.get("matched", [])],
        "",
        "## Missing must-have skills",
        *([f"- {s}" for s in gaps.get("missing_must_have", [])] or ["- none"]),
        "",
        "## Missing nice-to-have skills",
        *([f"- {s}" for s in gaps.get("missing_nice_to_have", [])] or ["- none"]),
        "",
        "## Free learning plan",
    ]
    for item in state.get("resources", []):
        lines.append(f"### {item['skill']}")
        lines += [f"- [{r['title']}]({r['url']})" + ("  _(fallback)_" if r["source"] == "fallback" else "")
                  for r in item["resources"]]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Graph builder (llm and tools are injected -> easy to test with fakes)
# ---------------------------------------------------------------------------
def build_graph(llm: BaseChatModel, tools: dict[str, BaseTool], checkpointer=None):
    writer_llm = llm  # you could use a different (more creative) model for writing

    # ---------------- nodes ----------------
    async def parse_job(state: AgentState) -> dict:
        t = time.perf_counter()
        text = (state.get("job_text") or "").strip()
        if len(text) < 80:
            return {"error": "The job advert is too short. Paste the full advert.",
                    "steps": [step("parse_job", t, "error", "job text < 80 chars")]}
        job = await ask_structured(llm, JobRequirements, prompts.PARSE_JOB_SYSTEM, text)
        return {
            "job": job.model_dump(),
            "steps": [step("parse_job", t, detail=f"{job.job_title}: {len(job.must_have_skills)} must-have, "
                                                   f"{len(job.nice_to_have_skills)} nice-to-have skills")],
        }

    async def read_cv(state: AgentState) -> dict:
        t = time.perf_counter()
        try:
            filename = state.get("cv_filename")
            if not filename:  # no file chosen -> ask the MCP server what exists
                files = await call_tool_with_retry(tools["list_cv_files"], {})
                files = files if isinstance(files, list) else [files]
                if not files:
                    raise ToolCallError("No CV files found in data/cv/")
                filename = files[0]
            cv_text = await call_tool_with_retry(tools["read_cv"], {"filename": filename})
            return {"cv_text": cv_text, "cv_filename": filename,
                    "steps": [step("read_cv", t, detail=f"MCP read_cv('{filename}') -> {len(cv_text)} chars")]}
        except ToolCallError as exc:
            # No sensible fallback for "your CV" -> stop safely with a clear message
            return {"error": f"Could not read the CV: {exc}", "steps": [step("read_cv", t, "error", str(exc))]}

    async def extract_profile(state: AgentState) -> dict:
        t = time.perf_counter()
        profile = await ask_structured(llm, CandidateProfile, prompts.EXTRACT_PROFILE_SYSTEM, state["cv_text"])
        return {"profile": profile.model_dump(),
                "steps": [step("extract_profile", t, detail=f"{len(profile.skills)} skills found in CV")]}

    async def analyze_gaps(state: AgentState) -> dict:
        t = time.perf_counter()
        job, profile = state["job"], state["profile"]
        try:
            raw = await call_tool_with_retry(tools["compare_skills"], {
                "required_skills": job["must_have_skills"],
                "nice_to_have_skills": job["nice_to_have_skills"],
                "candidate_skills": profile["skills"],
                "cv_text": state.get("cv_text", ""),  # second chance for skills the LLM left out
            })
            gaps = GapReport.model_validate(raw)
        except (ToolCallError, ValidationError) as exc:
            return {"error": f"Gap analysis failed: {exc}", "steps": [step("analyze_gaps", t, "error", str(exc))]}
        return {"gaps": gaps.model_dump(),
                "steps": [step("analyze_gaps", t, detail=f"score {gaps.match_score}, "
                                                        f"{len(gaps.missing_must_have)} must-have gaps")]}

    async def find_resources(state: AgentState) -> dict:
        t = time.perf_counter()
        gaps = state["gaps"]
        skills = (gaps["missing_must_have"] + gaps["missing_nice_to_have"])[: settings.max_gaps_to_research]
        semaphore = asyncio.Semaphore(2)  # be polite to the free search engine

        async def research(skill: str) -> SkillResources:
            async with semaphore:
                try:
                    found = await call_tool_with_retry(
                        tools["search_learning_resources"], {"skill": skill, "max_results": 3})
                    found = found if isinstance(found, list) else [found]
                    res = [LearningResource(**r, source="web_search") for r in found]
                except (ToolCallError, ValidationError, TypeError):
                    res = fallback_resources(skill)  # FALLBACK: never leave the user empty-handed
                return SkillResources(skill=skill, resources=res)

        results = await asyncio.gather(*(research(s) for s in skills))  # parallel tool calls
        n_fallback = sum(1 for r in results if r.resources and r.resources[0].source == "fallback")
        status = "fallback" if n_fallback else "ok"
        return {"resources": [r.model_dump() for r in results],
                "steps": [step("find_resources", t, status,
                               f"{len(skills)} skills: {len(skills) - n_fallback} web, {n_fallback} fallback")]}

    async def draft_letter(state: AgentState) -> dict:
        t = time.perf_counter()
        job, profile, gaps = state["job"], state["profile"], state["gaps"]
        feedback = state.get("review_feedback", "")
        feedback_block = (prompts.REVISION_FEEDBACK_BLOCK.format(previous=state.get("cover_letter", ""),
                                                                 feedback=feedback) if feedback else "")
        user = prompts.DRAFT_LETTER_USER.format(
            job_title=job["job_title"], company=job["company"],
            responsibilities="; ".join(job["key_responsibilities"]) or "not listed",
            name=profile["full_name"] or "the candidate (use the name at the top of the CV text)",
            experience="; ".join(profile["experience_highlights"]) or "not listed",
            projects="; ".join(profile["projects"]) or "not listed",
            matched=", ".join(m["required"] for m in gaps["matched"]) or "none",
            gaps=", ".join(gaps["missing_must_have"][:2]) or "none",
            feedback_block=feedback_block,
            task=prompts.TASK_EDIT if feedback else prompts.TASK_WRITE,
            cv_text=state.get("cv_text", "")[:4000],
            today=date.today().isoformat(),  # so the writer knows which roles have ended
        )
        msg = await writer_llm.ainvoke([SystemMessage(prompts.DRAFT_LETTER_SYSTEM), HumanMessage(user)])
        # .text joins only the text parts. Gemini and newer models return a list of
        # content blocks (text + hidden "thinking" signatures), not a plain string.
        letter = msg.text
        label = "revision" if feedback else "first draft"
        return {"cover_letter": letter.strip(), "review_feedback": "",
                "steps": [step("draft_letter", t, detail=f"{label}, {len(letter.split())} words")]}

    async def fact_check(state: AgentState) -> dict:
        """GROUNDING CHECK: ask the LLM which claims in the letter the CV does not support.

        It never blocks the run. If the check itself fails, the human still gets
        the draft, with a note that it was not checked.
        """
        t = time.perf_counter()
        if not settings.fact_check_enabled:
            return {"fact_check_result": {"checked": False, "claims": []},
                    "steps": [step("fact_check", t, "ok", "skipped (FACT_CHECK=0)")]}
        try:
            result = await ask_structured(
                llm, FactCheck, prompts.FACT_CHECK_SYSTEM,
                prompts.FACT_CHECK_USER.format(cv_text=state.get("cv_text", "")[:4000],
                                               letter=state["cover_letter"],
                                               today=date.today().isoformat()),
            )
        except Exception as exc:  # noqa: BLE001 - a failed check must not stop the agent
            return {"fact_check_result": {"checked": False, "claims": []},
                    "steps": [step("fact_check", t, "fallback", f"check failed, letter not verified: {exc}")]}
        claims = [c.model_dump() for c in result.unsupported_claims]
        detail = f"{len(claims)} unsupported claim(s)" if claims else "all claims supported by the CV"
        return {"fact_check_result": {"checked": True, "claims": claims},
                "steps": [step("fact_check", t, "ok", detail)]}

    def human_review(state: AgentState) -> dict:
        """HUMAN-IN-THE-LOOP. `interrupt()` pauses the graph and saves its state.

        The app shows the draft to the user. When the user answers, the app
        resumes the graph with Command(resume=decision) and interrupt() returns
        that decision. NOTE: on resume this node runs again from the top, so
        never put side effects (like saving files) BEFORE interrupt().
        """
        t = time.perf_counter()
        revisions = state.get("revision_count", 0)
        answer = interrupt({
            "question": "Approve this cover letter before it is saved?",
            "cover_letter": state["cover_letter"],
            "unsupported_claims": state.get("fact_check_result", {}).get("claims", []),
            "fact_checked": state.get("fact_check_result", {}).get("checked", False),
            "match_score": state["gaps"]["match_score"],
            "revision": revisions,
            "revisions_left": settings.max_revisions - revisions,
            "options": ["approve", "revise", "reject"],
        })
        decision = ReviewDecision.model_validate(answer)

        if decision.action == "revise" and revisions >= settings.max_revisions:
            # Never throw the letter away: show the same draft again so the user
            # can still edit it, approve it or reject it.
            return {"review_action": "limit",
                    "steps": [step("human_review", t, "error",
                                   "revision limit reached: edit the letter yourself, then approve or reject")]}
        update: dict[str, Any] = {"review_action": decision.action,
                                  "steps": [step("human_review", t, detail=f"human chose '{decision.action}'")]}
        if decision.action == "approve" and decision.edited_letter:
            update["cover_letter"] = decision.edited_letter.strip()
        if decision.action == "revise":
            claims = state.get("fact_check_result", {}).get("claims", [])
            history = state.get("flagged_history", [])
            parts = [decision.feedback.strip()] if decision.feedback.strip() else []
            if claims:  # the fact-check results are sent to the writer automatically
                parts.append(prompts.FACT_CHECK_FEEDBACK.format(
                    claims="\n".join(f"- \"{c['quote']}\" ({c['reason']})" for c in claims)))
            if history:  # claims fixed in earlier rounds must not come back
                parts.append(prompts.PAST_CLAIMS_FEEDBACK.format(
                    claims="\n".join(f"- \"{c['quote']}\"" for c in history)))
            update["review_feedback"] = "\n\n".join(parts) or "Make it more specific and concise."
            update["revision_count"] = revisions + 1
            seen = {c["quote"] for c in history}
            update["flagged_history"] = history + [c for c in claims if c["quote"] not in seen]
        return update

    async def save_outputs(state: AgentState) -> dict:
        """Runs ONLY after human approval: the 'important action'."""
        t = time.perf_counter()
        if not settings.save_files:  # public website: the user downloads PDFs instead
            return {"saved_files": [], "steps": [step("save_outputs", t, detail="approved; offered as PDF download")]}
        name = f"cover_letter_{state['job']['company']}"
        saved = []
        try:
            saved.append(await call_tool_with_retry(
                tools["save_cover_letter"], {"filename": name, "content": state["cover_letter"]}))
            saved.append(await call_tool_with_retry(
                tools["save_report"], {"filename": f"report_{state['job']['company']}", "content": build_report(state)}))
        except ToolCallError as exc:
            return {"error": f"Saving failed: {exc}", "saved_files": saved,
                    "steps": [step("save_outputs", t, "error", str(exc))]}
        return {"saved_files": saved, "steps": [step("save_outputs", t, detail=f"saved {len(saved)} files via MCP")]}

    async def save_report_only(state: AgentState) -> dict:
        t = time.perf_counter()
        if not settings.save_files:
            return {"saved_files": [], "steps": [step("save_report_only", t, detail="letter rejected; report offered as PDF")]}
        try:
            path = await call_tool_with_retry(
                tools["save_report"], {"filename": f"report_{state['job']['company']}", "content": build_report(state)})
            return {"saved_files": [path], "steps": [step("save_report_only", t, detail="letter rejected; report saved")]}
        except ToolCallError as exc:
            return {"error": str(exc), "steps": [step("save_report_only", t, "error", str(exc))]}

    def handle_error(state: AgentState) -> dict:
        t = time.perf_counter()
        return {"steps": [step("handle_error", t, "error", state.get("error", "unknown error"))]}

    # ---------------- routing functions ----------------
    def ok_or_error(next_node: str):
        def route(state: AgentState) -> str:
            return "handle_error" if state.get("error") else next_node
        return route

    def after_review(state: AgentState) -> str:
        return {"approve": "save_outputs", "revise": "draft_letter",
                "limit": "human_review"}.get(state["review_action"], "save_report_only")

    # ---------------- wiring ----------------
    g = StateGraph(AgentState)
    g.add_node("parse_job", parse_job, retry_policy=LLM_RETRY)
    g.add_node("read_cv", read_cv)
    g.add_node("extract_profile", extract_profile, retry_policy=LLM_RETRY)
    g.add_node("analyze_gaps", analyze_gaps)
    g.add_node("find_resources", find_resources)
    g.add_node("draft_letter", draft_letter, retry_policy=LLM_RETRY)
    g.add_node("fact_check", fact_check)
    g.add_node("human_review", human_review)
    g.add_node("save_outputs", save_outputs)
    g.add_node("save_report_only", save_report_only)
    g.add_node("handle_error", handle_error)

    g.add_edge(START, "parse_job")
    g.add_conditional_edges("parse_job", ok_or_error("read_cv"), ["read_cv", "handle_error"])
    g.add_conditional_edges("read_cv", ok_or_error("extract_profile"), ["extract_profile", "handle_error"])
    g.add_edge("extract_profile", "analyze_gaps")
    g.add_conditional_edges("analyze_gaps", ok_or_error("find_resources"), ["find_resources", "handle_error"])
    g.add_edge("find_resources", "draft_letter")
    g.add_edge("draft_letter", "fact_check")
    g.add_edge("fact_check", "human_review")
    g.add_conditional_edges("human_review", after_review,
                            ["save_outputs", "draft_letter", "save_report_only", "human_review"])
    g.add_edge("save_outputs", END)
    g.add_edge("save_report_only", END)
    g.add_edge("handle_error", END)

    # The checkpointer saves state after every step. It is REQUIRED for interrupt()
    return g.compile(checkpointer=checkpointer or InMemorySaver())
