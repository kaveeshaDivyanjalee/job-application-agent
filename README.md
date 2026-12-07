# Job Application Agent

An AI agent that helps you apply for a job **honestly**. Paste a job advert and choose your CV. The agent:

1. reads the advert and your CV,
2. compares your skills with the job and gives a match score,
3. finds **free courses** for the skills you are missing,
4. writes a cover letter,
5. **fact-checks every claim** in the letter against your CV,
6. waits for **you** to approve, revise or reject it. Nothing is saved before you approve.

Built with **LangGraph**, **two custom MCP servers**, a **FastAPI** backend and a **Next.js** frontend.
It runs on free tools only: a local model through Ollama, or the free Gemini tier.

![Review screen: two claims that are not in the CV are marked in the letter](docs/screenshots/3-review-fact-check.png)

## Screenshots

| | |
|---|---|
| ![Start](docs/screenshots/1-start.png) **1. Choose a CV and paste the advert** | ![Analysis](docs/screenshots/2-analysis.png) **2. Live progress, match score, free courses** |
| ![Revising](docs/screenshots/4-revising.png) **3. Revise: the agent fixes the flagged claims** | ![Changes](docs/screenshots/5-draft-changes.png) **4. Word-by-word changes between drafts** |
| ![Done](docs/screenshots/6-done-pdf.png) **5. Download the letter and skill report as PDF** | ![Admin](docs/screenshots/7-admin.png) **6. Private admin dashboard** |

Screenshots use the made-up sample CV (`data/cv/sample_cv.md`, "Alex Fernando") and a scripted test model, so the same flagged claims appear every time.

## What makes it interesting

| Feature | How it works |
|---|---|
| Multi-step agent | LangGraph `StateGraph` with 11 nodes and conditional routing |
| Custom MCP servers | `career-tools` (read CV, compare skills, save files) and `learning-search` (free web search), built with the official MCP Python SDK |
| Fact check (grounding) | a second LLM call compares the letter with the CV and flags claims the CV does not support; the review screen marks them in the letter |
| Human in the loop | LangGraph `interrupt()` + checkpointer: approve, revise with feedback (edit mode, so fixed claims stay fixed), or reject; a revision limit stops endless loops |
| Structured outputs | Pydantic v2 models with `with_structured_output` and one self-correction retry |
| Error handling | per-tool timeout + retries with back-off (tenacity), node `RetryPolicy`, fallback course links when search fails, friendly messages when the AI quota runs out |
| Deterministic skill matching | aliases, synonyms, plural/hyphen variants and a CV-text second check, so "RAG" or "AI/ML" are not reported as false gaps |
| Live web app | FastAPI streams each agent step to the browser with Server-Sent Events |
| PDF downloads | approved cover letter and skill report as PDF (fpdf2); the letter can only be downloaded after approval |
| Privacy for a public demo | `PUBLIC_DEMO=1`: visitors see the sample CV and only their own uploads, which are private and deleted after 60 minutes; nothing is saved on the server |
| Admin dashboard | `/admin`, protected by a token: runs per day, approval rate, common skill gaps, time per step, full step log per run (SQLite) |
| Tracing | step log for every run, plus optional Langfuse traces |
| Tests | 19 offline pytest tests with a fake LLM and the real MCP servers (agent, MCP tools, API, privacy, PDFs) |

## Architecture

```mermaid
graph LR
  UI[Next.js app] -- REST + live events (SSE) --> API[FastAPI]
  API --> G[LangGraph agent]
  G -- MCP stdio --> C[career-tools MCP server]
  G -- MCP stdio --> L[learning-search MCP server]
  G --> LLM[Ollama / Gemini / Groq]
  API --> DB[(SQLite run history)]
```

The agent graph:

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
  H -->|approve| SV[save_outputs]
  H -->|reject| SR[save_report_only]
  SV --> Z([end]); SR --> Z; E --> Z
```

## Run it on your computer

You need **Python 3.12** and **Node.js 20 or newer**.

**1. Choose a free model**
- Local: install [Ollama](https://ollama.com), then run `ollama pull qwen2.5:7b` (or `llama3.2:3b` on a low-RAM laptop).
- Or cloud: get a free Gemini key at [Google AI Studio](https://aistudio.google.com) and set `LLM_PROVIDER=gemini` in `.env`.
- Or no model at all: set `LLM_PROVIDER=demo` to click through the whole flow offline.

**2. Set up the project**
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
python -m pytest                # 19 tests, no model needed
```

**3. Start the app (two terminals)**
```bash
# Terminal 1: the API
uvicorn api.main:app --port 8000

# Terminal 2: the website
cd web
npm install          # first time only
npm run dev
```

- App: http://localhost:3001
- Admin dashboard: http://localhost:3001/admin (set `ADMIN_TOKEN` in `.env` first)
- API docs: http://localhost:8000/docs

Also available: a terminal app (`python app_cli.py --job data/jobs/sample_job.txt`) and the
first Streamlit version (`streamlit run app_streamlit.py`).

## Settings (`.env`)

| Setting | What it does |
|---|---|
| `LLM_PROVIDER` | `ollama`, `gemini`, `groq` or `demo` |
| `FACT_CHECK` | `1` = check every draft against the CV (default) |
| `MAX_REVISIONS` | how many times the user can click Revise (default 3) |
| `ADMIN_TOKEN` | password for `/admin`; empty = dashboard off |
| `PUBLIC_DEMO` | `1` for a public website: sample CV + private, temporary uploads, Admin link hidden, nothing saved on the server |
| `RUNS_PER_HOUR`, `RUNS_PER_DAY` | optional usage limits for a public demo (`0` = no limit) |
| `SIMULATE_SEARCH_FAILURE` | `1` = force the web search to fail, to demo the fallback links |
| `LANGFUSE_*` | optional tracing |

Your real CVs go in `data/cv/`. That folder is in `.gitignore`, except the sample CV.

## Project structure
```
mcp_servers/career_server.py           MCP server: read CV, compare skills, save files
mcp_servers/learning_search_server.py  MCP server: free web search
agent/graph.py      LangGraph nodes, routing, fact check, human review
agent/schemas.py    Pydantic data contracts
agent/prompts.py    prompts (writer, fact checker, edit-mode revisions)
agent/mcp_tools.py  MCP client + timeout/retry wrapper
agent/llm.py        Ollama / Gemini / Groq / demo model
api/main.py         FastAPI: runs, live events, decisions, CV upload, PDFs, admin
api/runs.py         runs the agent in the background and streams its steps
api/store.py        SQLite run history for the admin dashboard
api/pdf.py          PDF cover letter and skill report
web/src/app/        Next.js pages: / (user app) and /admin
web/src/components/ apply/ (start, progress, review, done) and admin/ (charts, runs)
tests/              agent, MCP server and API tests
```

## Tech stack
LangGraph · Model Context Protocol (MCP) · langchain-mcp-adapters · Ollama (Qwen 2.5) · Gemini ·
Pydantic v2 · tenacity · Langfuse · FastAPI · Server-Sent Events · SQLite · fpdf2 ·
Next.js 16 · React 19 · TypeScript · Tailwind CSS 4 · pytest
