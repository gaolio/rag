from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlmodel import Session, select

from rag.api.deps import get_current_tenant
from rag.core.db import get_session
from rag.core.models.entities import KnowledgeBase, Tenant
from rag.core.schemas.rag import RagAskRequest, RagAskResponse, SourceResponse
from rag.core.services import ask_service

router = APIRouter(prefix="/api/v1/rag", tags=["RAG"])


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
        # Missing or belonging to another tenant — do not leak existence.
        other = session.exec(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        ).first()
        if other is not None and other.tenant_id != tenant_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Knowledge base does not belong to this tenant",
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found",
        )
    return kb


@router.post("/ask", response_model=RagAskResponse)
def ask(
    body: RagAskRequest,
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
) -> RagAskResponse:
    _require_kb_for_tenant(session, kb_id=body.kb_id, tenant_id=tenant.id)
    try:
        result = ask_service.ask(
            question=body.question,
            tenant_id=tenant.id,
            kb_id=body.kb_id,
            top_k=body.top_k,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="RAG service temporarily unavailable",
        ) from exc

    return RagAskResponse(
        answer=result["answer"],
        question=result["question"],
        sources=[SourceResponse(**s) for s in result["sources"]],
        request_id=result.get("request_id"),
    )
