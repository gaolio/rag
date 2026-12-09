from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class KnowledgeBaseCreate(BaseModel):
    """创建知识库请求体。"""
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class KnowledgeBaseRead(BaseModel):
    """知识库详情响应模型。"""
    id: str
    tenant_id: str
    name: str
    description: str | None = None
    status: str
    created_at: datetime
