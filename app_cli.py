"""Terminal app.

Examples:
    python app_cli.py --job data/jobs/sample_job.txt
    python app_cli.py --job data/jobs/sample_job.txt --cv sample_cv.md
    python app_cli.py                      (then paste the advert, end with a line: END)
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from agent.runner import AgentRunner
from agent.tracing import format_steps


def read_multiline(prompt: str) -> str:
    print(prompt + "  (finish with a line containing only END)")
    lines = []
    for line in sys.stdin:
        if line.strip() == "END":
            break
        lines.append(line)
    return "".join(lines)


def ask_decision(request: dict) -> dict:
    print("\n" + "=" * 70)
    print(f"HUMAN REVIEW  |  match score {request['match_score']}/100  |  "
          f"revisions left: {request['revisions_left']}")
    print("=" * 70)
    print(request["cover_letter"])
    print("=" * 70)
    claims = request.get("unsupported_claims", [])
    if claims:
        print(f"FACT CHECK: {len(claims)} claim(s) not supported by your CV:")
        for c in claims:
            print(f'  - "{c["quote"]}": {c["reason"]}')
        print("Choose [r]evise and the agent will fix these automatically.")
    elif request.get("fact_checked"):
        print("FACT CHECK: every claim is supported by your CV.")
    else:
        print("FACT CHECK: not run. Read the letter carefully.")
    print("=" * 70)
    while True:
        can_revise = request["revisions_left"] > 0
        menu = "[a]pprove and save / [r]evise / [x] reject: " if can_revise else \
            "No revisions left. [a]pprove and save / [x] reject: "
        choice = input(menu).strip().lower()
        if choice in ("a", "approve"):
            return {"action": "approve"}
        if choice in ("r", "revise") and can_revise:
            return {"action": "revise", "feedback": input("What should change? ")}
        if choice in ("x", "reject"):
            return {"action": "reject"}


async def main() -> None:
    parser = argparse.ArgumentParser(description="Job Application Assistant Agent")
    parser.add_argument("--job", help="path to a text file with the job advert")
    parser.add_argument("--cv", help="CV file name inside data/cv/ (default: first file found)")
    args = parser.parse_args()

    job_text = Path(args.job).read_text(encoding="utf-8") if args.job else read_multiline("Paste the job advert")

    print("Starting MCP servers and the agent ...")
    runner = await AgentRunner.create()
    print(f"Run id: {runner.thread_id}\n")

    result = await runner.start(job_text, args.cv)
    while result.waiting_for_human:
        print("\nSteps so far:\n" + format_steps(result.state.get("steps", [])))
        result = await runner.resume(ask_decision(result.review_request))

    print("\nFinal step log:\n" + format_steps(result.state.get("steps", [])))
    if result.state.get("error"):
        print(f"\nStopped: {result.state['error']}")
    for f in result.state.get("saved_files", []):
        print(f"Saved: {f}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nCancelled.")
    except Exception as exc:  # show a clear message instead of a long traceback
        text = f"{type(exc).__name__}: {exc}"
        print(f"\nThe agent stopped: {text}")
        if "connect" in text.lower() or "refused" in text.lower():
            print("Hint: is Ollama running? Start it with 'ollama serve' and check 'ollama list'.")
        elif "not found" in text.lower() and "model" in text.lower():
            print("Hint: pull the model first, e.g. 'ollama pull qwen2.5:7b', and check OLLAMA_MODEL in .env.")
        sys.exit(1)
