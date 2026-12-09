from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class JobRead(BaseModel):
    """异步任务详情响应模型。"""
    id: str
    tenant_id: str
    type: str
    document_id: str | None = None
    status: str
    progress: int
    stage: str | None = None
    attempts: int
    celery_task_id: str | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime
