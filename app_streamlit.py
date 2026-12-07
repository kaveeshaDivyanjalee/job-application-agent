"""Web UI.   Run:  streamlit run app_streamlit.py"""

from __future__ import annotations

import asyncio

import pandas as pd
import streamlit as st

from agent.config import settings
from agent.runner import AgentRunner, RunResult

st.set_page_config(page_title="Job Application Agent", page_icon="💼", layout="wide")


def run_async(coro):
    return asyncio.run(coro)


def cv_files() -> list[str]:
    settings.cv_dir.mkdir(parents=True, exist_ok=True)
    return sorted(p.name for p in settings.cv_dir.iterdir() if p.suffix.lower() in {".pdf", ".md", ".txt"})


# ---------------- sidebar ----------------
with st.sidebar:
    st.header("Settings")
    model_name = {"ollama": settings.ollama_model, "gemini": settings.gemini_model,
                  "groq": settings.groq_model}.get(settings.llm_provider, "")
    st.write(f"**LLM:** {settings.llm_provider} ({model_name})")
    st.write(f"**Langfuse tracing:** {'on' if settings.langfuse_enabled else 'off'}")
    uploaded = st.file_uploader("Upload a CV (PDF / MD / TXT)", type=["pdf", "md", "txt"])
    if uploaded:
        (settings.cv_dir / uploaded.name).write_bytes(uploaded.getvalue())
        st.success(f"Saved {uploaded.name}")
    files = cv_files()
    cv_choice = st.selectbox("CV to use", files) if files else None
    if st.button("New run"):
        st.session_state.clear()
        st.rerun()

st.title("💼 Job Application Assistant Agent")
st.caption("LangGraph · custom MCP servers · local LLM · human approval · step tracing")

# ---------------- input ----------------
job_text = st.text_area("Paste the job advert", height=220, key="job_text")
if st.button("Run agent", type="primary", disabled=not (job_text and cv_choice)):
    with st.spinner("Agent working: reading CV, finding gaps, searching resources, drafting ..."):
        try:
            runner = run_async(AgentRunner.create())
            st.session_state.runner = runner
            st.session_state.result = run_async(runner.start(job_text, cv_choice))
        except Exception as exc:  # e.g. Ollama not running
            st.error(f"Agent failed: {exc}\n\nIs Ollama running? Try: `ollama serve`")

result: RunResult | None = st.session_state.get("result")
if not result:
    st.stop()

state = result.state

# ---------------- results ----------------
col1, col2 = st.columns([1, 1])
with col1:
    if gaps := state.get("gaps"):
        st.metric("Match score", f"{gaps['match_score']} / 100")
        st.write("**Matched:** " + (", ".join(m["required"] for m in gaps["matched"]) or "none"))
        st.write("**Missing must-have:** " + (", ".join(gaps["missing_must_have"]) or "none"))
        st.write("**Missing nice-to-have:** " + (", ".join(gaps["missing_nice_to_have"]) or "none"))
with col2:
    st.subheader("Free learning plan")
    for item in state.get("resources", []):
        with st.expander(item["skill"]):
            for r in item["resources"]:
                tag = " (fallback)" if r["source"] == "fallback" else ""
                st.markdown(f"- [{r['title']}]({r['url']}){tag}")

# ---------------- human-in-the-loop ----------------
if result.waiting_for_human:
    req = result.review_request
    st.subheader(f"✋ Your approval is needed (revisions left: {req['revisions_left']})")
    claims = req.get("unsupported_claims", [])
    if claims:
        lines = "\n".join(f"- **\"{c['quote']}\"**: {c['reason']}" for c in claims)
        st.warning(f"⚠️ Fact check: {len(claims)} claim(s) not supported by your CV.\n\n{lines}\n\n"
                   "Edit them below, or click **Revise**: the agent will fix them automatically.")
    elif req.get("fact_checked"):
        st.success("✔️ Fact check: every claim in the letter is supported by your CV.")
    else:
        st.info("ℹ️ The letter was not fact-checked. Read it carefully before approving.")
    edited = st.text_area("Cover letter draft (you can edit it directly)", req["cover_letter"], height=350)
    feedback = st.text_input("Feedback for a revision (optional)")
    a, b, c = st.columns(3)
    decision = None
    if a.button("✅ Approve & save"):
        decision = {"action": "approve", "edited_letter": edited if edited != req["cover_letter"] else None}
    no_revisions_left = req["revisions_left"] <= 0
    if no_revisions_left:
        st.info("No automatic revisions left. Edit the letter in the box above yourself, "
                "then click **Approve & save** (your edited text is what gets saved), or **Reject**.")
    if b.button("🔁 Revise", disabled=no_revisions_left):
        decision = {"action": "revise", "feedback": feedback}
    if c.button("❌ Reject"):
        decision = {"action": "reject"}
    if decision:
        with st.spinner("Continuing ..."):
            st.session_state.result = run_async(st.session_state.runner.resume(decision))
        st.rerun()
else:
    if state.get("error"):
        st.error(state["error"])
    for f in state.get("saved_files", []):
        st.success(f"Saved: {f}")
    if state.get("review_action") == "approve":
        st.subheader("Final cover letter")
        st.text(state.get("cover_letter", ""))

# ---------------- trace ----------------
st.subheader("Step log (trace)")
st.dataframe(pd.DataFrame(state.get("steps", [])), width="stretch", hide_index=True)
