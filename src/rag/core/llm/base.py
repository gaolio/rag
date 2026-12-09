from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional, TypedDict


class TokenUsage(TypedDict):
    prompt_tokens: int
    completion_tokens: int


class GenerateResult(TypedDict):
    text: str
    usage: TokenUsage
    raw: Any


class LLMProvider(ABC):
    """Abstract chat/completions provider."""

    @abstractmethod
    def generate(
        self,
        messages: list[dict[str, str]],
        *,
        model: Optional[str] = None,
        temperature: float = 0.2,
    ) -> GenerateResult:
        """Generate a completion from chat messages."""
