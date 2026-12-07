"""Run history in SQLite (built into Python, no server needed).

Every run is one row. The admin dashboard reads from here.
File: data/history.db (ignored by git: it can contain job titles you applied for).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,            -- running | review | done | error | interrupted
    decision TEXT,                   -- approve | reject | (empty)
    llm TEXT,
    cv_name TEXT,
    job_title TEXT,
    company TEXT,
    match_score REAL,
    revisions INTEGER DEFAULT 0,
    claims_flagged INTEGER DEFAULT 0,
    search_fallbacks INTEGER DEFAULT 0,
    total_ms INTEGER DEFAULT 0,
    error TEXT,
    missing_json TEXT DEFAULT '[]',
    steps_json TEXT DEFAULT '[]'
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class RunStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    # ------------------------------------------------------------------ writes
    def mark_interrupted(self) -> int:
        """Runs are kept in memory. After a restart, unfinished ones cannot continue."""
        with self._lock:
            cur = self._db.execute(
                "UPDATE runs SET status='interrupted', finished_at=? WHERE status IN ('running','review')", (_now(),))
            self._db.commit()
            return cur.rowcount

    def create(self, run_id: str, llm: str, cv_name: str) -> None:
        with self._lock:
            self._db.execute(
                "INSERT INTO runs (id, created_at, status, llm, cv_name) VALUES (?, ?, 'running', ?, ?)",
                (run_id, _now(), llm, cv_name),
            )
            self._db.commit()

    def update_from_state(self, run_id: str, status: str, state: dict[str, Any]) -> None:
        """Copy the useful parts of the agent state into the row."""
        steps = state.get("steps", [])
        job, gaps = state.get("job") or {}, state.get("gaps") or {}
        claims = sum(int(s["detail"].split()[0]) for s in steps
                     if s["step"] == "fact_check" and s["detail"][:1].isdigit())
        fallbacks = sum(1 for s in steps if s["step"] == "find_resources" and s["status"] == "fallback")
        decision = {"approve": "approve"}.get(state.get("review_action", ""), "")
        if status == "done" and not decision and any(s["step"] == "save_report_only" for s in steps):
            decision = "reject"
        with self._lock:
            self._db.execute(
                """UPDATE runs SET status=?, decision=?, job_title=?, company=?, match_score=?,
                   revisions=?, claims_flagged=?, search_fallbacks=?, total_ms=?, error=?,
                   missing_json=?, steps_json=?, finished_at=CASE WHEN ? IN ('done','error') THEN ? ELSE finished_at END
                   WHERE id=?""",
                (status, decision, job.get("job_title"), job.get("company"), gaps.get("match_score"),
                 state.get("revision_count", 0), claims, fallbacks, sum(s["duration_ms"] for s in steps),
                 state.get("error"), json.dumps(gaps.get("missing_must_have", []) + gaps.get("missing_nice_to_have", [])),
                 json.dumps(steps), status, _now(), run_id),
            )
            self._db.commit()

    def fail(self, run_id: str, message: str) -> None:
        with self._lock:
            self._db.execute("UPDATE runs SET status='error', error=?, finished_at=? WHERE id=?",
                             (message, _now(), run_id))
            self._db.commit()

    # ------------------------------------------------------------------ reads
    def list_runs(self, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM runs ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset)).fetchall()
        return [self._row(r) for r in rows]

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return self._row(row) if row else None

    def stats(self) -> dict[str, Any]:
        with self._lock:
            rows = [self._row(r) for r in self._db.execute("SELECT * FROM runs").fetchall()]
        finished = [r for r in rows if r["status"] == "done"]
        scored = [r["match_score"] for r in rows if r["match_score"] is not None]
        timed = [r["total_ms"] for r in finished if r["total_ms"]]
        missing = Counter(skill for r in rows for skill in r["missing"])
        today = datetime.now(timezone.utc).date()
        per_day = Counter(r["created_at"][:10] for r in rows)
        step_times: dict[str, list[int]] = {}
        for r in rows:
            for s in r["steps"]:
                step_times.setdefault(s["step"], []).append(s["duration_ms"])
        return {
            "total_runs": len(rows),
            "completed": len(finished),
            "approved": sum(1 for r in finished if r["decision"] == "approve"),
            "rejected": sum(1 for r in finished if r["decision"] == "reject"),
            "in_review": sum(1 for r in rows if r["status"] == "review"),
            "errors": sum(1 for r in rows if r["status"] == "error"),
            "interrupted": sum(1 for r in rows if r["status"] == "interrupted"),
            "avg_match_score": round(sum(scored) / len(scored), 1) if scored else None,
            "avg_run_seconds": round(sum(timed) / len(timed) / 1000, 1) if timed else None,
            "total_revisions": sum(r["revisions"] for r in rows),
            "total_claims_flagged": sum(r["claims_flagged"] for r in rows),
            "search_fallbacks": sum(r["search_fallbacks"] for r in rows),
            "top_missing_skills": [{"skill": s, "count": c} for s, c in missing.most_common(8)],
            "runs_per_day": [{"date": (d := (today - timedelta(days=i)).isoformat()), "count": per_day.get(d, 0)}
                             for i in range(13, -1, -1)],
            "avg_step_ms": {k: round(sum(v) / len(v)) for k, v in step_times.items()},
        }

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["missing"] = json.loads(d.pop("missing_json") or "[]")
        d["steps"] = json.loads(d.pop("steps_json") or "[]")
        return d
