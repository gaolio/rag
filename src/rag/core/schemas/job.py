from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class JobRead(BaseModel):
    id: str
    tenant_id: str
    type: str
    document_id: Optional[str] = None
    status: str
    progress: int
    stage: Optional[str] = None
    attempts: int
    celery_task_id: Optional[str] = None
    error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
