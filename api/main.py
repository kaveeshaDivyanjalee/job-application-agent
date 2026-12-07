"""FastAPI backend for the web app.

Run:   uvicorn api.main:app --reload --port 8000
Docs:  http://localhost:8000/docs   (interactive API documentation, made automatically)

User endpoints (no login):
    GET  /api/config                 which model is used, what is allowed
    GET  /api/cvs                    CV files this visitor can use
    POST /api/cvs                    upload a CV (PUBLIC_DEMO=1: private to the visitor, deleted after 1 hour)
    GET  /api/sample-job             sample advert text
    POST /api/runs                   start the agent -> {"id": ...}
    GET  /api/runs/{id}              current state (for page reloads)
    GET  /api/runs/{id}/events       live progress (Server-Sent Events)
    POST /api/runs/{id}/decision     approve / revise / reject
    GET  /api/runs/{id}/letter.pdf   approved cover letter as PDF
    GET  /api/runs/{id}/report.pdf   skill report as PDF

Admin endpoints (header  X-Admin-Token: <ADMIN_TOKEN from .env>):
    GET  /api/admin/stats
    GET  /api/admin/runs
    GET  /api/admin/runs/{id}
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import shutil
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from agent.config import ROOT, settings
from agent.graph import build_graph
from agent.llm import get_llm
from agent.mcp_tools import load_mcp_tools
from api.pdf import letter_pdf, report_pdf
from api.runs import RunManager
from api.store import RunStore

ALLOWED_CV_TYPES = {".pdf", ".md", ".txt"}
MAX_CV_BYTES = 5 * 1024 * 1024
SAMPLE_CV = "sample_cv.md"
PUBLIC_DEMO = settings.public_demo        # public website: sample CV + private, temporary uploads
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
VISITOR_DIR = "_visitors"                 # data/cv/_visitors/<visitor id>/<file>  (gitignored)
UPLOAD_TTL_S = int(os.getenv("UPLOAD_TTL_MINUTES", "60")) * 60
RUNS_PER_HOUR = int(os.getenv("RUNS_PER_HOUR", "0"))   # 0 = no limit
RUNS_PER_DAY = int(os.getenv("RUNS_PER_DAY", "0"))     # 0 = no limit, counts all visitors together
MODEL_NAMES = {"ollama": settings.ollama_model, "gemini": settings.gemini_model,
               "groq": settings.groq_model, "demo": "offline keyword demo"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    from langgraph.checkpoint.memory import InMemorySaver

    tools = await load_mcp_tools()                     # starts our MCP servers once
    graph = build_graph(get_llm(), tools, InMemorySaver())
    label = f"{settings.llm_provider} ({MODEL_NAMES.get(settings.llm_provider, '')})"
    store = RunStore(Path(os.getenv("HISTORY_DB", ROOT / "data" / "history.db")))
    store.mark_interrupted()
    app.state.manager = RunManager(graph, store, label)
    cleaner = asyncio.create_task(_clean_uploads_forever()) if PUBLIC_DEMO else None
    yield
    if cleaner:
        cleaner.cancel()


app = FastAPI(title="Job Application Agent API", version="1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    # comma-separated; a trailing "/" (easy to paste by mistake) is removed
    allow_origins=[o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "http://localhost:3001").split(",") if o.strip()],
    allow_methods=["*"],
    allow_headers=["*"],
)


def manager() -> RunManager:
    return app.state.manager


# ---------------------------------------------------------------------------- schemas
class StartRun(BaseModel):
    job_text: str = Field(min_length=80, description="The full job advert")
    cv_name: str


class Decision(BaseModel):
    action: Literal["approve", "revise", "reject"]
    feedback: str = ""
    edited_letter: str | None = None


# ---------------------------------------------------------------------------- user endpoints
@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/config")
def config():
    return {
        "llm_provider": settings.llm_provider,
        "llm_model": MODEL_NAMES.get(settings.llm_provider, ""),
        "langfuse": settings.langfuse_enabled,
        "fact_check": settings.fact_check_enabled,
        "max_revisions": settings.max_revisions,
        "uploads_allowed": True,
        "public_demo": PUBLIC_DEMO,
        "upload_ttl_minutes": UPLOAD_TTL_S // 60,
        "admin_enabled": bool(ADMIN_TOKEN),
    }


# ---------------------------------------------------------------------------- CV privacy
def visitor_id(x_visitor_id: str = Header(default="")) -> str:
    """A random id the browser makes once and keeps. It is NOT a login: it only keeps
    each visitor's uploaded CVs apart from everyone else's."""
    return x_visitor_id if re.fullmatch(r"[a-f0-9]{16,64}", x_visitor_id) else ""


def _visitor_folder(vid: str) -> Path:
    return settings.cv_dir / VISITOR_DIR / vid


def _clean_old_uploads() -> None:
    root = settings.cv_dir / VISITOR_DIR
    if not root.exists():
        return
    now = time.time()
    for folder in root.iterdir():
        for f in folder.glob("*"):
            if now - f.stat().st_mtime > UPLOAD_TTL_S:
                f.unlink(missing_ok=True)
        if folder.is_dir() and not any(folder.iterdir()):
            shutil.rmtree(folder, ignore_errors=True)


async def _clean_uploads_forever() -> None:
    while True:
        _clean_old_uploads()
        await asyncio.sleep(300)


def _cvs_for(vid: str) -> list[dict]:
    """PUBLIC_DEMO: the sample CV + this visitor's own uploads only.
    On your own PC: every CV in data/cv (your private files never leave your machine)."""
    settings.cv_dir.mkdir(parents=True, exist_ok=True)
    if not PUBLIC_DEMO:
        names = sorted(p.name for p in settings.cv_dir.iterdir()
                       if p.is_file() and p.suffix.lower() in ALLOWED_CV_TYPES)
        return [{"name": n, "label": n, "sample": n == SAMPLE_CV} for n in names]
    out = [{"name": SAMPLE_CV, "label": SAMPLE_CV, "sample": True}]
    if vid and _visitor_folder(vid).exists():
        _clean_old_uploads()
        for p in sorted(_visitor_folder(vid).iterdir()):
            out.append({"name": f"{VISITOR_DIR}/{vid}/{p.name}", "label": p.name, "sample": False})
    return out


@app.get("/api/cvs")
def list_cvs(vid: str = Depends(visitor_id)):
    return _cvs_for(vid)


@app.post("/api/cvs")
async def upload_cv(file: UploadFile = File(...), vid: str = Depends(visitor_id)):
    name = file.filename or "cv"
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_CV_TYPES:
        raise HTTPException(400, "Please upload a PDF, Markdown (.md) or text (.txt) file.")
    data = await file.read()
    if len(data) > MAX_CV_BYTES:
        raise HTTPException(400, "The file is larger than 5 MB.")
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.basename(name)).strip("._") or f"cv{ext}"
    if PUBLIC_DEMO:
        if not vid:
            raise HTTPException(400, "Missing visitor id. Reload the page and try again.")
        folder = _visitor_folder(vid)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / safe).write_bytes(data)
        return {"name": f"{VISITOR_DIR}/{vid}/{safe}", "label": safe, "sample": False}
    if safe == SAMPLE_CV:
        safe = f"my_{safe}"
    (settings.cv_dir / safe).write_bytes(data)
    return {"name": safe, "label": safe, "sample": False}


# ---------------------------------------------------------------------------- optional usage limits
_recent_runs: dict[str, deque] = defaultdict(deque)
_all_runs: deque = deque()


def _check_limits(key: str) -> None:
    """Off by default (RUNS_PER_HOUR=0, RUNS_PER_DAY=0). Turn on in .env if the demo gets busy."""
    now = time.time()
    if RUNS_PER_DAY:
        while _all_runs and now - _all_runs[0] > 86400:
            _all_runs.popleft()
        if len(_all_runs) >= RUNS_PER_DAY:
            raise HTTPException(429, "Today's free demo limit is used up. Please try again tomorrow.")
    if RUNS_PER_HOUR:
        mine = _recent_runs[key]
        while mine and now - mine[0] > 3600:
            mine.popleft()
        if len(mine) >= RUNS_PER_HOUR:
            wait = int((3600 - (now - mine[0])) // 60) + 1
            raise HTTPException(429, f"You've reached the demo limit. Try again in {wait} minutes.")
        mine.append(now)
    if RUNS_PER_DAY:
        _all_runs.append(now)


@app.get("/api/sample-job")
def sample_job():
    return {"text": (ROOT / "data" / "jobs" / "sample_job.txt").read_text(encoding="utf-8")}


@app.post("/api/runs", status_code=201)
async def start_run(body: StartRun, request: Request, vid: str = Depends(visitor_id)):
    if body.cv_name not in {c["name"] for c in _cvs_for(vid)}:
        raise HTTPException(404, "That CV was not found. Uploaded CVs are deleted after a while, so upload it again.")
    _check_limits(vid or (request.client.host if request.client else "unknown"))
    run = manager().start(body.job_text, body.cv_name)
    return {"id": run.id}


def _get_run(run_id: str):
    run = manager().runs.get(run_id)
    if not run:
        raise HTTPException(404, "Run not found. It may have been lost when the server restarted.")
    return run


@app.get("/api/runs/{run_id}")
async def get_run(run_id: str):
    return await manager().view(_get_run(run_id))


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str, after: int = -1):
    run = _get_run(run_id)

    async def stream():
        async for event in manager().events(run, after):
            yield f"id: {event['id']}\nevent: {event['type']}\ndata: {json.dumps(event['data'])}\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/runs/{run_id}/decision")
async def decide(run_id: str, body: Decision):
    run = _get_run(run_id)
    if run.status != "review":
        raise HTTPException(409, "This run is not waiting for your decision.")
    if body.action == "revise" and run.review and run.review.get("revisions_left", 0) <= 0:
        raise HTTPException(409, "No revisions left. Edit the letter yourself, then approve or reject.")
    manager().decide(run, body.model_dump())
    return {"ok": True, "after": len(run.events) - 1}


# ---------------------------------------------------------------------------- PDF downloads
async def _final_state(run_id: str) -> dict:
    run = _get_run(run_id)
    if run.status != "done":
        raise HTTPException(409, "The files are ready when the run is finished.")
    return dict((await manager().graph.aget_state(manager().config(run.id))).values)


def _pdf(data: bytes, filename: str) -> Response:
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text or "job").strip("_").lower() or "job"


@app.get("/api/runs/{run_id}/letter.pdf")
async def download_letter(run_id: str):
    state = await _final_state(run_id)
    if state.get("review_action") != "approve":   # human approval is required before the letter leaves
        raise HTTPException(403, "Only an approved letter can be downloaded.")
    company = _slug(state.get("job", {}).get("company", ""))
    return _pdf(letter_pdf(state["cover_letter"]), f"cover_letter_{company}.pdf")


@app.get("/api/runs/{run_id}/report.pdf")
async def download_report(run_id: str):
    state = await _final_state(run_id)
    company = _slug(state.get("job", {}).get("company", ""))
    return _pdf(report_pdf(state.get("job", {}), state.get("gaps", {}), state.get("resources", [])),
                f"skill_report_{company}.pdf")


# ---------------------------------------------------------------------------- admin endpoints
def require_admin(x_admin_token: str = Header(default="")):
    if not ADMIN_TOKEN:
        raise HTTPException(503, "Admin dashboard is off. Set ADMIN_TOKEN in .env and restart the API.")
    if not secrets.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(401, "Wrong admin token.")


@app.get("/api/admin/stats", dependencies=[Depends(require_admin)])
def admin_stats():
    return {**manager().store.stats(), "llm": manager().llm_label}


@app.get("/api/admin/runs", dependencies=[Depends(require_admin)])
def admin_runs(limit: int = 50, offset: int = 0):
    return manager().store.list_runs(min(limit, 200), offset)


@app.get("/api/admin/runs/{run_id}", dependencies=[Depends(require_admin)])
def admin_run(run_id: str):
    row = manager().store.get(run_id)
    if not row:
        raise HTTPException(404, "Run not found.")
    return row
