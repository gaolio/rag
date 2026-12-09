from __future__ import annotations

from rag.core.llm.base import LLMProvider
from rag.core.llm.ollama import OllamaProvider
from rag.core.llm.openai_compatible import OpenAICompatibleProvider
from rag.utils.config import Config


def get_llm_provider(provider_name: str | None = None) -> LLMProvider:
    """按配置名称构造 LLM 提供商实例。

    Args:
        provider_name: 提供商名；默认读 Config.LLM_PROVIDER。

    Returns:
        LLMProvider 实现。
    """
    name = (provider_name or Config.LLM_PROVIDER or "ollama").strip().lower()
    if name == "ollama":
        return OllamaProvider()
    if name in {"openai_compatible", "openai"}:
        return OpenAICompatibleProvider()
    raise ValueError(f"Unknown LLM_PROVIDER: {name}")
