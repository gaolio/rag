from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class DocumentRead(BaseModel):
    """文档详情响应模型。"""
    id: str
    tenant_id: str
    kb_id: str
    title: str
    source_type: str
    storage_path: str
    content_type: str | None = None
    checksum: str | None = None
    version: int
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
