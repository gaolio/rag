from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


def _uuid_str() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(SQLModel, table=True):
    __tablename__ = "tenants"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    name: str
    status: str = Field(default="active")
    created_at: datetime = Field(default_factory=_utcnow)


class ApiKey(SQLModel, table=True):
    __tablename__ = "api_keys"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    name: str
    key_hash: str
    prefix: str
    status: str = Field(default="active")
    created_at: datetime = Field(default_factory=_utcnow)


class KnowledgeBase(SQLModel, table=True):
    __tablename__ = "knowledge_bases"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    name: str
    description: Optional[str] = Field(default=None)
    status: str = Field(default="active")
    created_at: datetime = Field(default_factory=_utcnow)


class Document(SQLModel, table=True):
    __tablename__ = "documents"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    kb_id: str = Field(index=True)
    title: str
    source_type: str = Field(default="upload")
    storage_path: str
    content_type: Optional[str] = Field(default=None)
    checksum: Optional[str] = Field(default=None)
    version: int = Field(default=1)
    status: str = Field(default="pending")  # pending|indexing|ready|failed|deleted
    error_message: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class Job(SQLModel, table=True):
    __tablename__ = "jobs"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    type: str  # ingest|reindex|delete
    document_id: Optional[str] = Field(default=None, index=True)
    status: str = Field(default="pending")  # pending|running|succeeded|failed
    progress: int = Field(default=0)  # 0-100
    stage: Optional[str] = Field(default=None)
    attempts: int = Field(default=0)
    celery_task_id: Optional[str] = Field(default=None)
    error: Optional[str] = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
