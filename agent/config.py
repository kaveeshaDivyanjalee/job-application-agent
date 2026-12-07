"""All settings in one place. Values come from the .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    # ---- LLM ------------------------------------------------------------
    # "ollama" (local, free, no key)  |  "gemini" (free tier key)  |  "groq" (free tier key)
    llm_provider: str = os.getenv("LLM_PROVIDER", "ollama")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    groq_model: str = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

    # ---- Paths ----------------------------------------------------------
    cv_dir: Path = Path(os.getenv("CV_DIR", ROOT / "data" / "cv"))
    output_dir: Path = Path(os.getenv("OUTPUT_DIR", ROOT / "output"))

    # ---- Agent behaviour ------------------------------------------------
    max_gaps_to_research: int = int(os.getenv("MAX_GAPS_TO_RESEARCH", "5"))
    max_revisions: int = int(os.getenv("MAX_REVISIONS", "3"))
    tool_timeout_s: float = float(os.getenv("TOOL_TIMEOUT_S", "30"))
    tool_max_attempts: int = int(os.getenv("TOOL_MAX_ATTEMPTS", "3"))
    # Check the letter against the CV before human review (1 extra LLM call)
    fact_check_enabled: bool = os.getenv("FACT_CHECK", "1") != "0"

    # Public website mode: visitors' CVs stay private and nothing is written to the server's disk.
    public_demo: bool = os.getenv("PUBLIC_DEMO", "0") == "1"
    # Save approved letters/reports to output/ (on by default on your PC, off in public mode).
    save_files: bool = os.getenv("SAVE_FILES", "0" if os.getenv("PUBLIC_DEMO", "0") == "1" else "1") != "0"

    # ---- Tracing (Langfuse) ---------------------------------------------
    langfuse_enabled: bool = field(
        default_factory=lambda: bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))
    )


settings = Settings()
