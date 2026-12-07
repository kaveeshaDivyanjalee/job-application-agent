"""
Career MCP Server  (custom, built from scratch with the official MCP Python SDK)
==============================================================================

This is a *Model Context Protocol* server. Any MCP client (our LangGraph agent,
Claude Desktop, VS Code, the MCP Inspector ...) can start it and use its tools.

Tools exposed:
    1. list_cv_files      -> which CV files are available
    2. read_cv            -> read a CV (.pdf / .md / .txt) and return plain text
    3. compare_skills     -> deterministic skill-gap analysis (no LLM needed)
    4. save_cover_letter  -> write the APPROVED cover letter to disk
    5. save_report        -> write the gap + learning-plan report to disk

Run it alone for testing:
    python mcp_servers/career_server.py            (stdio transport)
    mcp dev mcp_servers/career_server.py           (opens the MCP Inspector UI)
"""

from __future__ import annotations

import os
import re
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Configuration (paths come from environment variables so the client decides)
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
CV_DIR = Path(os.getenv("CV_DIR", ROOT / "data" / "cv")).resolve()
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", ROOT / "output")).resolve()
ALLOWED_CV_TYPES = {".pdf", ".md", ".txt"}
MAX_CV_CHARS = 20_000  # protect the LLM context window

mcp = FastMCP("career-tools", log_level="WARNING")  # keep the terminal quiet


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _safe_path(base: Path, filename: str) -> Path:
    """Stop path-traversal attacks such as '../../etc/passwd'.

    The agent (an LLM) chooses the filename, so we must never trust it.
    """
    candidate = (base / filename).resolve()
    if base != candidate and base not in candidate.parents:
        raise ValueError(f"Access denied: '{filename}' is outside {base.name}/")
    return candidate


def _safe_filename(name: str, default_ext: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(name).stem).strip("_") or "file"
    return f"{stem}{default_ext}"


# Common abbreviations -> canonical skill names
SKILL_ALIASES = {
    "ml": "machine learning",
    "dl": "deep learning",
    "ai": "artificial intelligence",
    "nlp": "natural language processing",
    "cv": "computer vision",
    "llm": "large language models",
    "llms": "large language models",
    "genai": "generative ai",
    "js": "javascript",
    "ts": "typescript",
    "k8s": "kubernetes",
    "gcp": "google cloud",
    "aws": "amazon web services",
    "postgres": "postgresql",
    "sklearn": "scikit-learn",
    "scikit learn": "scikit-learn",
    "tf": "tensorflow",
    "rag": "retrieval augmented generation",
    "ci/cd": "cicd",
    "ci cd": "cicd",
}


# The other direction: full name -> short forms ("large language models" -> llm, llms)
REVERSE_ALIASES: dict[str, list[str]] = {}
for _short, _full in SKILL_ALIASES.items():
    REVERSE_ALIASES.setdefault(_full, []).append(_short)

# Different phrases for the same skill that aliases cannot catch
SKILL_SYNONYMS = {
    "api integration": ["apis", "rest apis", "api"],
    "api integrations": ["apis", "rest apis", "api"],
    "api development": ["apis", "rest apis", "api"],
}


def _normalise(skill: str) -> str:
    s = skill.lower().strip()
    s = re.sub(r"\(.*?\)", "", s)          # drop "(advanced)" etc.
    s = re.sub(r"[^a-z0-9+#/.\- ]", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .-")
    return SKILL_ALIASES.get(s, s)


def _variants(text: str) -> list[str]:
    """One skill written several ways: as written, with its alias, and without a plural 's'.

    "RAG" -> ["rag", "retrieval augmented generation"];  "LLMs" -> ["llms", "llm", "large language models"]
    """
    raw = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+#/.\- ]", " ", re.sub(r"\(.*?\)", "", text.lower()))).strip(" .-")
    out = [raw, raw.replace("-", " "), _normalise(text), _normalise(raw.replace("-", " "))]
    if raw.endswith("s") and len(raw) > 3:
        out += [raw[:-1], SKILL_ALIASES.get(raw[:-1], raw[:-1])]
    # full names also try their short forms, and known synonyms
    for v in list(out):
        out += REVERSE_ALIASES.get(v, []) + SKILL_SYNONYMS.get(v, [])
    return [v for v in dict.fromkeys(out) if v]


def _parts(skill: str) -> list[str]:
    """Split combined skills: "AI/ML" -> ai/ml, ai, ml, artificial intelligence, machine learning ..."""
    pieces = [skill, *[p for p in re.split(r"\s*(?:/|,|\bor\b|\band\b|&)\s*", skill) if p.strip()]]
    return list(dict.fromkeys(v for p in pieces for v in _variants(p)))


def _one_match(r: str, c: str) -> bool:
    if r == c:
        return True
    # "python" matches "python programming"; "docker" matches "docker compose"
    if re.search(rf"\b{re.escape(r)}\b", c) or re.search(rf"\b{re.escape(c)}\b", r):
        return True
    return SequenceMatcher(None, r, c).ratio() >= 0.85  # small typos / plurals


def _matches(required: str, candidate_skills: list[str]) -> str | None:
    """Return the candidate skill that matches `required`, or None.

    Combined skills are split, so "AI/ML" is matched by "Machine Learning" and
    "LangChain/LangGraph" by "LangChain".
    """
    req_parts = _parts(required)
    for original in candidate_skills:
        for c in _parts(original):
            if any(_one_match(r, c) for r in req_parts):
                return original
    return None


def _found_in_text(required: str, text: str) -> bool:
    """Second chance: is the skill (or one of its other names) written in the CV text?

    The LLM's skill list sometimes leaves out group names such as "Machine learning"
    or "AI / LLM", so we also search the raw CV. Only names of 3+ characters are
    searched, so short words like "go" or "c" cannot match by accident.
    """
    clean = " " + re.sub(r"[^a-z0-9+#./-]+", " ", text.lower()) + " "
    for term in _parts(required):
        if len(term) >= 3 and re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", clean):
            return True
    return False


# ---------------------------------------------------------------------------
# MCP tools
# ---------------------------------------------------------------------------
@mcp.tool()
def list_cv_files() -> list[str]:
    """List the CV files available to read (PDF, Markdown or text)."""
    if not CV_DIR.exists():
        return []
    return sorted(p.name for p in CV_DIR.iterdir() if p.suffix.lower() in ALLOWED_CV_TYPES)


@mcp.tool()
def read_cv(filename: str) -> str:
    """Read a CV file and return its plain text.

    Args:
        filename: name of the file inside the CV folder, e.g. "my_cv.pdf".
    """
    path = _safe_path(CV_DIR, filename)
    if path.suffix.lower() not in ALLOWED_CV_TYPES:
        raise ValueError(f"Unsupported file type '{path.suffix}'. Use .pdf, .md or .txt")
    if not path.exists():
        raise FileNotFoundError(f"CV '{filename}' not found. Available: {list_cv_files()}")

    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        text = "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    else:
        text = path.read_text(encoding="utf-8", errors="ignore")

    text = text.strip()
    if not text:
        raise ValueError("The CV is empty or is a scanned image PDF with no text layer.")
    return text[:MAX_CV_CHARS]


@mcp.tool()
def compare_skills(
    required_skills: list[str],
    candidate_skills: list[str],
    nice_to_have_skills: list[str] | None = None,
    cv_text: str = "",
) -> dict:
    """Compare job skills with the candidate's skills and find the gaps.

    Deterministic (rule-based) so the result is repeatable and testable.
    Each job skill is matched first against the extracted skill list, then
    (if cv_text is given) against the full CV text.
    Returns matched skills, missing must-have skills, missing nice-to-have
    skills and a weighted match score from 0 to 100.
    """
    nice_to_have_skills = nice_to_have_skills or []

    def evidence(skill: str) -> str | None:
        hit = _matches(skill, candidate_skills)
        if hit:
            return hit
        if cv_text and _found_in_text(skill, cv_text):
            return "mentioned in CV text"
        return None

    matched, missing_must, missing_nice = [], [], []
    for skill in required_skills:
        hit = evidence(skill)
        (matched.append({"required": skill, "evidence": hit}) if hit else missing_must.append(skill))

    nice_matched = 0
    for skill in nice_to_have_skills:
        hit = evidence(skill)
        if hit:
            nice_matched += 1
            matched.append({"required": skill, "evidence": hit})
        else:
            missing_nice.append(skill)

    # Must-have skills count 80%, nice-to-have 20%
    must_part = (len(required_skills) - len(missing_must)) / len(required_skills) if required_skills else 1
    nice_part = nice_matched / len(nice_to_have_skills) if nice_to_have_skills else 1
    score = round(100 * (0.8 * must_part + 0.2 * nice_part), 1)

    return {
        "matched": matched,
        "missing_must_have": missing_must,
        "missing_nice_to_have": missing_nice,
        "match_score": score,
    }


@mcp.tool()
def save_cover_letter(filename: str, content: str) -> str:
    """Save an APPROVED cover letter as a Markdown file. Returns the saved path."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = _safe_path(OUTPUT_DIR, f"{stamp}_{_safe_filename(filename, '.md')}")
    path.write_text(content, encoding="utf-8")
    return str(path)


@mcp.tool()
def save_report(filename: str, content: str) -> str:
    """Save the skill-gap and learning-plan report as Markdown. Returns the path."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = _safe_path(OUTPUT_DIR, f"{stamp}_{_safe_filename(filename, '.md')}")
    path.write_text(content, encoding="utf-8")
    return str(path)


if __name__ == "__main__":
    # stdio = the client starts this file as a child process and talks over stdin/stdout
    mcp.run(transport="stdio")
