from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlmodel import Session, select

from rag.api.deps import get_current_tenant
from rag.core.db import get_session
from rag.core.models.entities import KnowledgeBase, Tenant
from rag.core.schemas.kb import KnowledgeBaseCreate, KnowledgeBaseRead

router = APIRouter(prefix="/api/v1/knowledge-bases", tags=["knowledge-bases"])


@router.post(
    "",
    response_model=KnowledgeBaseRead,
    status_code=status.HTTP_201_CREATED,
)
def create_knowledge_base(
    body: KnowledgeBaseCreate,
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
) -> KnowledgeBase:
    """为当前租户创建知识库。"""
    kb = KnowledgeBase(
        tenant_id=tenant.id,
        name=body.name,
        description=body.description,
    )
    session.add(kb)
    session.commit()
    session.refresh(kb)
    return kb


@router.get("", response_model=list[KnowledgeBaseRead])
def list_knowledge_bases(
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
) -> list[KnowledgeBase]:
    """列出当前租户下的全部知识库。"""
    return list(
        session.exec(
            select(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant.id)
        ).all()
    )
