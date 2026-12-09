from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TypedDict


class TokenUsage(TypedDict):
    """Token 用量：prompt / completion 计数。"""
    prompt_tokens: int
    completion_tokens: int


class GenerateResult(TypedDict):
    """LLM 生成结果：文本、用量与原始响应。"""
    text: str
    usage: TokenUsage
    raw: Any


class LLMProvider(ABC):
    """聊天补全提供商抽象基类。"""

    @abstractmethod
    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        temperature: float = 0.2,
    ) -> GenerateResult:
        """根据聊天消息生成补全结果。"""
