from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlmodel import Session, select

from rag.core.models.entities import Document, Job, KnowledgeBase
from rag.utils.config import Config
from rag.worker.tasks import delete_document, ingest_document

_ALLOWED_EXTENSIONS = {".md", ".pdf"}
_CONTENT_TYPES = {
    ".md": "text/markdown",
    ".pdf": "application/pdf",
}


def _utcnow() -> datetime:
    """返回当前 UTC 时间。"""
    return datetime.now(UTC)


def _extension(filename: str) -> str:
    """提取文件名后缀（小写）。"""
    return Path(filename).suffix.lower()


def _require_kb_for_tenant(
    session: Session, *, kb_id: str, tenant_id: str
) -> KnowledgeBase:
    """校验知识库归属当前租户，否则 404。"""
    kb = session.exec(
        select(KnowledgeBase).where(
            KnowledgeBase.id == kb_id,
            KnowledgeBase.tenant_id == tenant_id,
        )
    ).first()
    if kb is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found",
        )
    return kb


def _read_upload(file: UploadFile) -> tuple[bytes, str, str, str | None]:
    """读取并校验上传文件，返回字节、安全文件名、后缀与 content_type。"""
    filename = file.filename or ""
    ext = _extension(filename)
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .md and .pdf files are allowed",
        )
    data = file.file.read()
    safe_name = Path(filename).name
    content_type = file.content_type or _CONTENT_TYPES.get(ext)
    return data, safe_name, ext, content_type


def _store_file(
    *,
    tenant_id: str,
    kb_id: str,
    doc_id: str,
    safe_name: str,
    data: bytes,
) -> str:
    """将文件写入 UPLOAD_DIR 下的租户/知识库/文档目录。"""
    rel_dir = Path(tenant_id) / kb_id / doc_id
    dest_dir = Config.resolve_path(Config.UPLOAD_DIR) / rel_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / safe_name
    dest_path.write_bytes(data)
    return str(rel_dir / safe_name)


def upload_document(
    session: Session,
    *,
    tenant_id: str,
    kb_id: str,
    file: UploadFile,
) -> Document:
    """保存上传文件，创建 pending 文档与入库 Job。"""
    _require_kb_for_tenant(session, kb_id=kb_id, tenant_id=tenant_id)

    data, safe_name, _ext, content_type = _read_upload(file)
    checksum = hashlib.sha256(data).hexdigest()
    doc_id = str(uuid.uuid4())
    storage_path = _store_file(
        tenant_id=tenant_id,
        kb_id=kb_id,
        doc_id=doc_id,
        safe_name=safe_name,
        data=data,
    )

    document = Document(
        id=doc_id,
        tenant_id=tenant_id,
        kb_id=kb_id,
        title=safe_name,
        source_type="upload",
        storage_path=storage_path,
        content_type=content_type,
        checksum=checksum,
        version=1,
        status="pending",
    )
    job = Job(
        tenant_id=tenant_id,
        type="ingest",
        document_id=doc_id,
        status="pending",
        progress=0,
        celery_task_id=None,
    )
    session.add(document)
    session.add(job)
    session.commit()
    session.refresh(document)
    session.refresh(job)
    ingest_document.delay(job.id)
    return document


def get_document(
    session: Session, *, tenant_id: str, doc_id: str
) -> Document:
    """按租户与文档 ID 查询文档，不存在则 404。"""
    document = session.exec(
        select(Document).where(
            Document.id == doc_id,
            Document.tenant_id == tenant_id,
        )
    ).first()
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return document


def reupload_document(
    session: Session,
    *,
    tenant_id: str,
    doc_id: str,
    file: UploadFile,
) -> Document:
    """升版本、替换文件并入队入库；索引中则 409。"""
    document = get_document(session, tenant_id=tenant_id, doc_id=doc_id)
    if document.status == "indexing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is currently indexing",
        )
    if document.status == "deleted":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    data, safe_name, _ext, content_type = _read_upload(file)
    checksum = hashlib.sha256(data).hexdigest()
    storage_path = _store_file(
        tenant_id=document.tenant_id,
        kb_id=document.kb_id,
        doc_id=document.id,
        safe_name=safe_name,
        data=data,
    )

    document.version = (document.version or 1) + 1
    document.title = safe_name
    document.storage_path = storage_path
    document.content_type = content_type
    document.checksum = checksum
    document.status = "pending"
    document.error_message = None
    document.updated_at = _utcnow()

    job = Job(
        tenant_id=tenant_id,
        type="ingest",
        document_id=document.id,
        status="pending",
        progress=0,
        celery_task_id=None,
    )
    session.add(document)
    session.add(job)
    session.commit()
    session.refresh(document)
    session.refresh(job)
    ingest_document.delay(job.id)
    return document


def soft_delete_document(
    session: Session, *, tenant_id: str, doc_id: str
) -> Document:
    """标记文档删除并入队向量清理任务。"""
    document = get_document(session, tenant_id=tenant_id, doc_id=doc_id)
    if document.status == "deleted":
        return document
    if document.status == "indexing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is currently indexing",
        )

    document.status = "deleted"
    document.updated_at = _utcnow()
    job = Job(
        tenant_id=tenant_id,
        type="delete",
        document_id=document.id,
        status="pending",
        progress=0,
        celery_task_id=None,
    )
    session.add(document)
    session.add(job)
    session.commit()
    session.refresh(document)
    session.refresh(job)
    delete_document.delay(job.id)
    return document


def get_job(session: Session, *, tenant_id: str, job_id: str) -> Job:
    """按租户与 Job ID 查询任务，不存在则 404。"""
    job = session.exec(
        select(Job).where(Job.id == job_id, Job.tenant_id == tenant_id)
    ).first()
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    return job
