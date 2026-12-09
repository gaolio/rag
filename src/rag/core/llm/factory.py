from __future__ import annotations

from rag.core.llm.base import LLMProvider
from rag.core.llm.ollama import OllamaProvider
from rag.core.llm.openai_compatible import OpenAICompatibleProvider
from rag.utils.config import Config


def get_llm_provider(provider_name: str | None = None) -> LLMProvider:
    name = (provider_name or Config.LLM_PROVIDER or "ollama").strip().lower()
    if name == "ollama":
        return OllamaProvider()
    if name in {"openai_compatible", "openai"}:
        return OpenAICompatibleProvider()
    raise ValueError(f"Unknown LLM_PROVIDER: {name}")
