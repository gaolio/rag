from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from rag.core.llm.base import GenerateResult, LLMProvider
from rag.utils.config import Config


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI 兼容 HTTP API 的 LLM 提供商。"""
    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        default_model: str | None = None,
    ) -> None:
        """初始化 API Key、Base URL 与默认模型。"""
        self.api_key = api_key if api_key is not None else Config.OPENAI_API_KEY
        self.base_url = (base_url or Config.OPENAI_BASE_URL).rstrip("/")
        self.default_model = default_model or Config.OPENAI_MODEL

    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
    ) -> GenerateResult:
        """调用 /chat/completions 生成回复。"""
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": model or self.default_model,
            "messages": messages,
            "temperature": temperature,
        }
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        request = urllib.request.Request(
            url, data=body, headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as resp:
                raw: dict[str, Any] = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"OpenAI-compatible request failed ({exc.code}): {detail}"
            ) from exc

        choices = raw.get("choices") or []
        text = ""
        if choices:
            message = choices[0].get("message") or {}
            text = message.get("content") or ""
        usage_raw = raw.get("usage") or {}
        return {
            "text": text,
            "usage": {
                "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
                "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
            },
            "raw": raw,
        }
