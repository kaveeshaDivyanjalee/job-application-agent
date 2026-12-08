# Job Application Agent

An AI agent that helps you apply for a job **honestly**. Paste a job advert and choose your CV. The agent:

1. reads the advert and your CV,
2. compares your skills with the job and gives a match score,
3. finds **free courses** for the skills you are missing,
4. writes a cover letter,
5. **fact-checks every claim** in the letter against your CV,
6. waits for **you** to approve, revise or reject it. Nothing is saved before you approve.

Built with **LangGraph** and **LangChain**, **two custom MCP servers**, a **FastAPI** backend and a **Next.js** frontend.
It runs on free tools only: a local model through Ollama, or the free Gemini tier.

**Live demo: [job-application-agent-delta.vercel.app](https://job-application-agent-delta.vercel.app)**
(website on Vercel, agent backend on Microsoft Azure App Service. The free backend sleeps when idle,
so the first visit can take a minute to wake it up. Use the sample CV or upload your own; uploads are
private and deleted after 60 minutes.)

![Review screen: two claims that are not in the CV are marked in the letter](docs/screenshots/3-review-fact-check.png)

## Screenshots

| | |
|---|---|
| ![Start](docs/screenshots/1-start.png) **1. Choose a CV and paste the advert** | ![Analysis](docs/screenshots/2-analysis.png) **2. Live progress, match score, free courses** |
| ![Revising](docs/screenshots/4-revising.png) **3. Revise: the agent fixes the flagged claims** | ![Changes](docs/screenshots/5-draft-changes.png) **4. Word-by-word changes between drafts** |
| ![Done](docs/screenshots/6-done-pdf.png) **5. Download the letter and skill report as PDF** | ![Admin](docs/screenshots/7-admin.png) **6. Private admin dashboard** |

Screenshots use the made-up sample CV (`data/cv/sample_cv.md`, "Alex Fernando") and a scripted test model, so the same flagged claims appear every time.

## Tracing with Langfuse

Every run is traced in [Langfuse](https://langfuse.com) Cloud (free Hobby plan). Each LangGraph node,
Gemini call and MCP tool call shows up with its input, output, time and tokens.

![Langfuse trace: the draft_letter node and the Gemini call inside it, with the prompt](docs/screenshots/8-langfuse-trace.png)

The agent pauses for human review, so one application becomes several traces (start, each Revise, Approve).
They share one session id, so Langfuse groups them into one session:

![Langfuse session: five traces of one application](docs/screenshots/9-langfuse-session.png)

In this example run, the fact check flagged a different unsupported claim in each of the first three drafts,
and the fourth draft passed. The cost Langfuse shows is its estimate at Gemini's list price; the free tier
was not charged.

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
| Tracing | Langfuse Cloud (free Hobby plan): every node, Gemini call and MCP tool call with inputs, outputs and timings, grouped by session; plus a built-in step log for every run |
| Cloud deployment | website on Vercel, agent backend on Azure App Service, both redeployed by GitHub on every push; a public-demo mode with a "waking up" screen for the free plans |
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

## Deployment (how the live demo is hosted)

| Part | Host | Plan | Address |
|---|---|---|---|
| Website (`web/`, Next.js built to static files) | **Vercel** | Hobby (free) | https://job-application-agent-delta.vercel.app |
| Agent backend (`api/`, LangGraph agent, MCP servers) | **Microsoft Azure App Service**, Linux, Python 3.12, Central India | F1 Free (Azure for Students) | `https://job-agent-plan-….azurewebsites.net` |
| AI model | **Google Gemini API** (`gemini-3.5-flash-lite`) | Free tier | |
| CI/CD | **GitHub Actions** (backend, workflow added by Azure Deployment Center) and **Vercel Git integration** (website) | Free | Every push to `main` redeploys both |

Why two hosts: the backend needs a normal long-running Python server (it keeps each run in memory between
review clicks, streams live steps with Server-Sent Events and starts the MCP servers), so it runs on App
Service. The website is plain static files, so on Vercel it opens instantly even while the free backend is
waking up.

**Backend: Azure App Service**
1. Create a Web App: Publish **Code**, **Python 3.12**, **Linux**, pricing plan **Free F1**.
   (If a region says the F1 quota is 0, pick another region; Central India worked here.)
2. Deployment Center: Source **GitHub**, this repo, branch `main`. Azure adds the GitHub Actions workflow.
   If "role assignment already exists" appears, turn on SCM Basic Auth Publishing Credentials and choose
   **Basic authentication**.
3. Startup command: `python -m uvicorn api.main:app --host 0.0.0.0 --port 8000`
4. Environment variables: `LLM_PROVIDER=gemini`, `GEMINI_MODEL`, `GOOGLE_API_KEY`, `PUBLIC_DEMO=1`,
   `ADMIN_TOKEN`, `MAX_REVISIONS=3`, `SCM_DO_BUILD_DURING_DEPLOYMENT=true`,
   and `CORS_ORIGINS` = the Vercel address (no `/` at the end)
5. Check: `https://<backend>/api/health` answers `{"ok": true}`

**Website: Vercel**
1. Import the repo, set **Root Directory** to `web` (framework Next.js), deploy.
2. `web/.env.production` holds `NEXT_PUBLIC_API_URL` = the backend address (public, not a secret).

Notes:
- The F1 plan has a daily CPU limit and goes idle without visitors; the website shows "Starting the server…" and retries.
- The hosted demo uses `PUBLIC_DEMO=1` and no Langfuse keys, so visitors' CVs stay private.
- Azure Static Web Apps (Free) can also host `web/out` where the subscription's allowed regions include it,
  and `render.yaml` is a ready Render Blueprint for the backend.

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
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Langfuse tracing (free Hobby plan at cloud.langfuse.com). Leave them empty on a public demo, so visitors' CVs are never sent to Langfuse |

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

## AI models

**Used in this project**

| Provider | Model | Notes |
|---|---|---|
| Google Gemini (free tier) | `gemini-3.5-flash-lite` | Used for all demo runs. About 1 to 2 s per LLM step. Set `LLM_PROVIDER=gemini`, `GOOGLE_API_KEY` and `GEMINI_MODEL` (needs `pip install langchain-google-genai`) |
| Ollama (local) | `qwen2.5:7b` | First full runs, on my laptop. About 45 to 85 s per LLM step. `ollama pull qwen2.5:7b` |

**Also supported** (switch in `.env`, not tested by me)

| Provider | Model | How to use it |
|---|---|---|
| Ollama (low-RAM laptop) | `llama3.2:3b` | `ollama pull llama3.2:3b`, then `OLLAMA_MODEL=llama3.2:3b` |
| Groq (free tier) | `llama-3.3-70b-versatile` | `pip install langchain-groq`, then `LLM_PROVIDER=groq` and `GROQ_API_KEY` |
| Demo (offline) | rule-based fake model, no AI | `LLM_PROVIDER=demo`, for trying the app without any model |

Switching models is only a setting in `.env`, with no code change.

The same model does every language task: reading the advert, understanding the CV, writing the letter and
fact-checking it. Skill matching is plain Python (no AI), so the match score is repeatable.

## Technologies used

**AI agent**

| Technology | Version | What it does here |
|---|---|---|
| LangGraph | 1.2 | The agent: steps, routing, human-review pause (`interrupt`), checkpointer, retry policies |
| LangChain (core) | 1.9 | Model interface, chat messages, structured outputs, tools |
| Model Context Protocol (MCP) Python SDK | 1.30 | The two custom MCP servers (FastMCP, stdio) |
| langchain-mcp-adapters | 0.3 | Connects the agent to the MCP servers |
| langchain-ollama / langchain-google-genai / langchain-groq | 1.2 / optional / optional | Connect to each model provider |
| Pydantic | 2.14 | Data contracts and structured LLM outputs with validation |
| tenacity | 9.1 | Timeouts and retries with back-off for tool calls |
| ddgs (DuckDuckGo search) | 9.16 | Free web search for learning resources, no API key |
| pypdf | 7.x | Reads PDF CVs |
| Langfuse | 5.3 | Tracing of every node, LLM call and MCP tool call (Langfuse Cloud, free Hobby plan) |
| python-dotenv | 1.x | Loads settings from `.env` |

**Backend**

| Technology | Version | What it does here |
|---|---|---|
| FastAPI | 0.165 | REST API: start runs, send decisions, upload CVs, download PDFs, admin |
| Uvicorn | 0.55 | Runs the API server |
| Server-Sent Events (SSE) | | Streams each agent step to the browser live |
| SQLite | built into Python | Run history for the admin dashboard |
| fpdf2 | 2.9 | Makes the cover letter and skill report PDFs |
| python-multipart | 0.0.x | CV file uploads |

**Frontend**

| Technology | Version | What it does here |
|---|---|---|
| Next.js (App Router) | 16.5 | Web app: user flow at `/`, dashboard at `/admin` |
| React | 19.3 | UI components |
| TypeScript | 5 | Type-safe frontend code |
| Tailwind CSS | 4.3 | Styling and design tokens |
| lucide-react | 1.88 | Icons |
| jsdiff (`diff`) | 9.0 | Word-by-word comparison between letter drafts |
| Geist Sans + Geist Serif | 1.9 | Fonts (bundled, work offline) |
| ESLint | 10 | Code checks |

**Hosting and CI/CD**

| Technology | What it does here |
|---|---|
| Microsoft Azure App Service (Linux, F1 Free) | Runs the FastAPI agent backend and the MCP servers |
| Vercel (Hobby) | Hosts the Next.js website as static files |
| GitHub Actions | Builds and deploys the backend to Azure on every push |
| Vercel Git integration | Rebuilds the website on every push |
| Azure for Students | Free Azure subscription used for the backend |

**Testing and tools**

| Technology | What it does here |
|---|---|
| pytest + pytest-asyncio | 19 offline tests: agent graph, MCP tools, API, privacy, PDFs |
| FastAPI TestClient (httpx) | Calls the real API in tests |
| Fake LLM | Repeatable tests without a model or internet |
| Python 3.12, Node.js 20+ | Runtimes |
