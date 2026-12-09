from __future__ import annotations

import ollama

from rag.core.llm.base import GenerateResult, LLMProvider
from rag.utils.config import Config


class OllamaProvider(LLMProvider):
    """基于本地/远程 Ollama 的 LLM 提供商。"""
    def __init__(
        self,
        *,
        base_url: str | None = None,
        default_model: str | None = None,
    ) -> None:
        """初始化 Ollama 客户端与默认模型。"""
        self.base_url = base_url or Config.OLLAMA_BASE_URL
        self.default_model = default_model or Config.OLLAMA_MODEL
        self._client = ollama.Client(host=self.base_url)

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
    ) -> GenerateResult:
        """调用 Ollama chat 接口生成回复。"""
        response = self._client.chat(
            model=model or self.default_model,
            messages=messages,
            options={"temperature": temperature},
        )
        message = response.get("message") or {}
        text = message.get("content") or ""
        prompt_tokens = int(response.get("prompt_eval_count") or 0)
        completion_tokens = int(response.get("eval_count") or 0)
        return {
            "text": text,
            "usage": {
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            },
            "raw": response,
        }
