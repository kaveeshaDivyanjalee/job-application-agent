"""LLM factory: one function returns a chat model for the chosen provider.

Default = Ollama, which runs open models on YOUR computer: free, no API key,
no internet needed, and your CV never leaves your machine.
"""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel

from agent.config import settings


def get_llm(temperature: float = 0.0) -> BaseChatModel:
    provider = settings.llm_provider.lower()

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=settings.ollama_model,
            base_url=settings.ollama_base_url,
            temperature=temperature,
            num_ctx=8192,  # enough context for a CV + job advert
        )

    if provider == "gemini":  # free tier key from Google AI Studio
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=settings.gemini_model, temperature=temperature)

    if provider == "groq":  # free tier key from console.groq.com
        from langchain_groq import ChatGroq

        return ChatGroq(model=settings.groq_model, temperature=temperature)

    if provider == "demo":  # offline keyword demo, no API key (see agent/demo_llm.py)
        from agent.demo_llm import DemoLLM

        return DemoLLM()

    raise ValueError(f"Unknown LLM_PROVIDER '{provider}'. Use ollama, gemini, groq or demo.")
