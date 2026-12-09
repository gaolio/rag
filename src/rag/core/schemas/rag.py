from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RagAskRequest(BaseModel):
    """RAG 问答请求体。"""
    kb_id: str = Field(..., min_length=1, description="Knowledge base id")
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)


class SourceResponse(BaseModel):
    """单条引用源响应模型。"""
    citation_id: str
    chunk_id: str
    document_id: str
    content: str
    score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RagAskResponse(BaseModel):
    """RAG 问答响应模型。"""
    answer: str
    question: str
    sources: list[SourceResponse]
    request_id: str | None = None
