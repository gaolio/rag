from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlmodel import Field, SQLModel


def _uuid_str() -> str:
    """生成 UUID 字符串主键。"""
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    """返回当前 UTC 时间。"""
    return datetime.now(UTC)


class Tenant(SQLModel, table=True):
    """租户表实体。"""
    __tablename__ = "tenants"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    name: str
    status: str = Field(default="active")
    created_at: datetime = Field(default_factory=_utcnow)


class ApiKey(SQLModel, table=True):
    """API Key 表实体（仅存哈希与前缀）。"""
    __tablename__ = "api_keys"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    name: str
    key_hash: str
    prefix: str
    status: str = Field(default="active")
    created_at: datetime = Field(default_factory=_utcnow)


class KnowledgeBase(SQLModel, table=True):
    """知识库表实体。"""
    __tablename__ = "knowledge_bases"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    name: str
    description: str | None = Field(default=None)
    status: str = Field(default="active")
    created_at: datetime = Field(default_factory=_utcnow)


class Document(SQLModel, table=True):
    """文档表实体（含版本与入库状态）。"""
    __tablename__ = "documents"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    kb_id: str = Field(index=True)
    title: str
    source_type: str = Field(default="upload")
    storage_path: str
    content_type: str | None = Field(default=None)
    checksum: str | None = Field(default=None)
    version: int = Field(default=1)
    status: str = Field(default="pending")  # pending|indexing|ready|failed|deleted
    error_message: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class Job(SQLModel, table=True):
    """异步任务表实体（入库/删除等）。"""
    __tablename__ = "jobs"

    id: str = Field(default_factory=_uuid_str, primary_key=True)
    tenant_id: str = Field(index=True)
    type: str  # ingest|reindex|delete
    document_id: str | None = Field(default=None, index=True)
    status: str = Field(default="pending")  # pending|running|succeeded|failed
    progress: int = Field(default=0)  # 0-100
    stage: str | None = Field(default=None)
    attempts: int = Field(default=0)
    celery_task_id: str | None = Field(default=None)
    error: str | None = Field(default=None)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
