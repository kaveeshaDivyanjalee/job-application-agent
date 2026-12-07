"""API tests: the real FastAPI app + real MCP servers + the fake LLM.

Covers: starting a run, live events, revise, approve, admin login and stats,
CV upload checks. Runs offline (web search is forced to fail -> fallback links).
"""

import json

import pytest
from fastapi.testclient import TestClient

from tests.fakes import FakeLLM

JOB = open("data/jobs/sample_job.txt", encoding="utf-8").read()


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("SIMULATE_SEARCH_FAILURE", "1")
    monkeypatch.setenv("HISTORY_DB", str(tmp_path / "history.db"))
    import agent.mcp_tools as mt
    import agent.tracing as tr
    import api.main as main
    from agent.config import Settings

    fast = Settings(output_dir=tmp_path / "out", tool_max_attempts=1)
    monkeypatch.setattr(mt, "settings", fast)
    monkeypatch.setattr(tr, "settings", fast)
    monkeypatch.setattr(main, "get_llm", lambda: FakeLLM())
    monkeypatch.setattr(main, "ADMIN_TOKEN", "secret")
    with TestClient(main.app) as c:
        yield c


def read_events(client, run_id, after=-1):
    """Read the live event stream until the phase ends (review / done / error)."""
    events = []
    with client.stream("GET", f"/api/runs/{run_id}/events?after={after}") as r:
        kind = None
        for line in r.iter_lines():
            if line.startswith("event: "):
                kind = line[7:]
            elif line.startswith("data: "):
                events.append((kind, json.loads(line[6:])))
                if kind in ("review", "done", "error"):
                    break
    return events


def test_full_run_with_revise_and_approve(client):
    run_id = client.post("/api/runs", json={"job_text": JOB, "cv_name": "sample_cv.md"}).json()["id"]

    events = read_events(client, run_id)
    kinds = [k for k, _ in events]
    assert kinds.count("step") >= 6 and kinds[-1] == "review"
    review = events[-1][1]
    assert review["unsupported_claims"]            # the fake fact-checker flags draft 1
    assert review["revisions_left"] == 3

    after = client.post(f"/api/runs/{run_id}/decision", json={"action": "revise"}).json()["after"]
    events = read_events(client, run_id, after)
    assert events[-1][0] == "review" and len(events[-1][1]["drafts"]) == 2   # both drafts kept for compare

    after = client.post(f"/api/runs/{run_id}/decision",
                        json={"action": "approve", "edited_letter": "My final letter"}).json()["after"]
    events = read_events(client, run_id, after)
    assert events[-1][0] == "done" and len(events[-1][1]["saved_files"]) == 2

    state = client.get(f"/api/runs/{run_id}").json()
    assert state["status"] == "done" and state["cover_letter"] == "My final letter"

    # the approved letter and the report download as real PDF files
    letter = client.get(f"/api/runs/{run_id}/letter.pdf")
    assert letter.status_code == 200 and letter.headers["content-type"] == "application/pdf"
    assert letter.content.startswith(b"%PDF") and "cover_letter_novatech" in letter.headers["content-disposition"]
    report = client.get(f"/api/runs/{run_id}/report.pdf")
    assert report.status_code == 200 and report.content.startswith(b"%PDF")

    # a decision on a finished run is refused
    assert client.post(f"/api/runs/{run_id}/decision", json={"action": "approve"}).status_code == 409


def test_admin_needs_token_and_shows_stats(client):
    assert client.get("/api/admin/stats").status_code == 401
    run_id = client.post("/api/runs", json={"job_text": JOB, "cv_name": "sample_cv.md"}).json()["id"]
    read_events(client, run_id)
    after = client.post(f"/api/runs/{run_id}/decision", json={"action": "reject"}).json()["after"]
    assert read_events(client, run_id, after)[-1][0] == "done"
    # a rejected letter can never be downloaded, but the report can
    assert client.get(f"/api/runs/{run_id}/letter.pdf").status_code == 403
    assert client.get(f"/api/runs/{run_id}/report.pdf").status_code == 200

    stats = client.get("/api/admin/stats", headers={"X-Admin-Token": "secret"}).json()
    assert stats["total_runs"] == 1 and stats["rejected"] == 1 and stats["total_claims_flagged"] == 1
    runs = client.get("/api/admin/runs", headers={"X-Admin-Token": "secret"}).json()
    assert runs[0]["job_title"] == "Junior AI Engineer" and runs[0]["steps"]


def test_bad_inputs_are_refused(client):
    assert client.post("/api/runs", json={"job_text": "too short", "cv_name": "sample_cv.md"}).status_code == 422
    assert client.post("/api/runs", json={"job_text": JOB, "cv_name": "missing.pdf"}).status_code == 404
    bad = client.post("/api/cvs", files={"file": ("virus.exe", b"x", "application/octet-stream")})
    assert bad.status_code == 400
    assert client.get("/api/runs/nope").status_code == 404


def test_public_mode_keeps_each_visitors_cv_private(client, monkeypatch):
    import shutil

    import api.main as main
    from agent.config import settings

    monkeypatch.setattr(main, "PUBLIC_DEMO", True)
    import dataclasses

    import agent.graph as graph_module
    monkeypatch.setattr(graph_module, "settings", dataclasses.replace(settings, save_files=False))  # public site: nothing written to disk
    alice, bob = {"X-Visitor-Id": "a" * 32}, {"X-Visitor-Id": "b" * 32}
    try:
        # nobody sees the owner's CV folder: only the sample is listed
        assert [c["name"] for c in client.get("/api/cvs").json()] == ["sample_cv.md"]

        up = client.post("/api/cvs", headers=alice, files={"file": ("alice cv.md", b"# Alice\nSkills: Python, SQL", "text/markdown")})
        assert up.status_code == 200 and up.json()["label"] == "alice_cv.md"
        alice_cv = up.json()["name"]

        assert alice_cv in [c["name"] for c in client.get("/api/cvs", headers=alice).json()]
        assert alice_cv not in [c["name"] for c in client.get("/api/cvs", headers=bob).json()]
        # bob cannot run the agent on alice's CV
        assert client.post("/api/runs", headers=bob, json={"job_text": JOB, "cv_name": alice_cv}).status_code == 404

        # alice can, the agent reads it through MCP, and approving saves nothing on the server
        run_id = client.post("/api/runs", headers=alice, json={"job_text": JOB, "cv_name": alice_cv}).json()["id"]
        assert read_events(client, run_id)[-1][0] == "review"
        after = client.post(f"/api/runs/{run_id}/decision", json={"action": "approve"}).json()["after"]
        done = read_events(client, run_id, after)[-1]
        assert done[0] == "done" and done[1]["saved_files"] == []
        assert client.get(f"/api/runs/{run_id}/letter.pdf").status_code == 200
    finally:
        shutil.rmtree(settings.cv_dir / "_visitors", ignore_errors=True)
