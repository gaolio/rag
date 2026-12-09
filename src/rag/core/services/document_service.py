from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlmodel import Session, select

from rag.core.models.entities import Document, Job, KnowledgeBase
from rag.utils.config import Config
from rag.worker.tasks import ingest_document

_ALLOWED_EXTENSIONS = {".md", ".pdf"}
_CONTENT_TYPES = {
    ".md": "text/markdown",
    ".pdf": "application/pdf",
}


def _extension(filename: str) -> str:
    return Path(filename).suffix.lower()


def _require_kb_for_tenant(
    session: Session, *, kb_id: str, tenant_id: str
) -> KnowledgeBase:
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


def upload_document(
    session: Session,
    *,
    tenant_id: str,
    kb_id: str,
    file: UploadFile,
) -> Document:
    """Save upload under UPLOAD_DIR, create pending Document + ingest Job."""
    _require_kb_for_tenant(session, kb_id=kb_id, tenant_id=tenant_id)

    filename = file.filename or ""
    ext = _extension(filename)
    if ext not in _ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .md and .pdf files are allowed",
        )

    data = file.file.read()
    checksum = hashlib.sha256(data).hexdigest()
    doc_id = str(uuid.uuid4())
    safe_name = Path(filename).name

    rel_dir = Path(tenant_id) / kb_id / doc_id
    dest_dir = Config.resolve_path(Config.UPLOAD_DIR) / rel_dir
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / safe_name
    dest_path.write_bytes(data)

    storage_path = str(rel_dir / safe_name)
    content_type = file.content_type or _CONTENT_TYPES.get(ext)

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
