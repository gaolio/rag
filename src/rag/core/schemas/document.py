from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class DocumentRead(BaseModel):
    id: str
    tenant_id: str
    kb_id: str
    title: str
    source_type: str
    storage_path: str
    content_type: Optional[str] = None
    checksum: Optional[str] = None
    version: int
    status: str
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime
