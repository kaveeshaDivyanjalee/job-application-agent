# 💼 Job Application Assistant Agent

A multi-step AI agent built with **LangGraph** and **two custom MCP servers**.
Paste a job advert → the agent reads your CV, finds your skill gaps, finds free
learning resources, and drafts an honest cover letter that **you approve before it is saved**.

Runs **100% free and local**: open-source LLM via Ollama, free web search, self-hosted tracing.

## Features
| Feature | How |
|---|---|
| Multi-step agent | LangGraph `StateGraph` with 10 nodes and conditional routing |
| Custom MCP servers | `career-tools` (read CV, compare skills, save files) and `learning-search` (free web search), built with the official MCP Python SDK |
| Structured outputs | Pydantic models + `with_structured_output`, with one self-correction retry |
| Error handling | per-tool timeout + 3 retries with exponential back-off (tenacity), node-level `RetryPolicy`, fallback learning links, safe error route |
| Grounding check | `fact_check` step: the LLM compares the draft with the CV and flags unsupported claims before you see it; "Revise" fixes them automatically |
| Human-in-the-loop | `interrupt()` + checkpointer: approve / revise with feedback / reject |
| Tracing | built-in step log (JSON) + full Langfuse traces |
| Security | path-traversal protection, file-type allow-list, CV stays on your machine |
| Tests | 11 pytest tests, offline, with a fake LLM and the real MCP servers |

## Architecture
```mermaid
graph TD
  S([start]) --> P[parse_job · LLM]
  P -->|ok| R[read_cv · MCP]
  P -->|error| E[handle_error]
  R -->|ok| X[extract_profile · LLM]
  R -->|error| E
  X --> G[analyze_gaps · MCP compare_skills]
  G -->|ok| F[find_resources · MCP search + fallback]
  G -->|error| E
  F --> D[draft_letter · LLM]
  D --> FC[fact_check · LLM vs CV]
  FC --> H{human_review · interrupt}
  H -->|revise| D
  H -->|approve| SV[save_outputs · MCP]
  H -->|reject| SR[save_report_only · MCP]
  SV --> Z([end]); SR --> Z; E --> Z
```

## Quick start
```bash
# 1. Local LLM (free) - install Ollama from ollama.com, then:
ollama pull qwen2.5:7b          # or llama3.2:3b on a low-RAM laptop

# 2. Project
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env

# 3. Run
python -m pytest                                  # tests (no LLM needed)
python app_cli.py --job data/jobs/sample_job.txt  # terminal app
streamlit run app_streamlit.py                    # web UI
```

Demo the fallback: set `SIMULATE_SEARCH_FAILURE=1` in `.env` and run again.

## Project structure
```
mcp_servers/career_server.py           custom MCP server: CV, skill comparison, saving
mcp_servers/learning_search_server.py  custom MCP server: free web search
agent/graph.py      LangGraph nodes, routing, fact check, human-in-the-loop
agent/schemas.py    Pydantic data contracts
agent/mcp_tools.py  MCP client + timeout/retry wrapper
agent/fallbacks.py  fallback learning links
agent/tracing.py    step log + Langfuse
agent/runner.py     start / resume helper used by both apps
app_cli.py, app_streamlit.py
tests/
```

## Tech stack
LangGraph · Model Context Protocol (MCP) · langchain-mcp-adapters · Ollama (Qwen 2.5) ·
Pydantic v2 · tenacity · Langfuse · Streamlit · pytest
