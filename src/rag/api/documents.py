from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlmodel import Session

from rag.api.deps import get_current_tenant
from rag.core.db import get_session
from rag.core.models.entities import Document, Tenant
from rag.core.schemas.document import DocumentRead
from rag.core.services import document_service

kb_documents_router = APIRouter(
    prefix="/api/v1/knowledge-bases",
    tags=["documents"],
)
documents_router = APIRouter(
    prefix="/api/v1/documents",
    tags=["documents"],
)


@kb_documents_router.post(
    "/{kb_id}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def upload_document(
    kb_id: str,
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
    file: Annotated[UploadFile, File(...)],
) -> Document:
    """上传文档到指定知识库并触发入库任务。

    Args:
        kb_id: 知识库 ID。
        tenant: 当前租户。
        session: 数据库会话。
        file: 上传的文件（.md / .pdf）。

    Returns:
        新建的文档记录。
    """
    return document_service.upload_document(
        session,
        tenant_id=tenant.id,
        kb_id=kb_id,
        file=file,
    )


@documents_router.get("/{doc_id}", response_model=DocumentRead)
def get_document(
    doc_id: str,
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
) -> Document:
    """按 ID 获取当前租户下的文档。"""
    return document_service.get_document(
        session,
        tenant_id=tenant.id,
        doc_id=doc_id,
    )


@documents_router.post("/{doc_id}/reupload", response_model=DocumentRead)
def reupload_document(
    doc_id: str,
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
    file: Annotated[UploadFile, File(...)],
) -> Document:
    """重新上传文档内容并触发重新入库。"""
    return document_service.reupload_document(
        session,
        tenant_id=tenant.id,
        doc_id=doc_id,
        file=file,
    )


@documents_router.delete("/{doc_id}", response_model=DocumentRead)
def delete_document(
    doc_id: str,
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
) -> Document:
    """软删除文档并触发向量清理任务。"""
    return document_service.soft_delete_document(
        session,
        tenant_id=tenant.id,
        doc_id=doc_id,
    )
