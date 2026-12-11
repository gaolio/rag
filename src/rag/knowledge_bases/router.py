from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from rag.deps import get_db
from rag.knowledge_bases import service
from rag.knowledge_bases.schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseRead,
    KnowledgeBaseUpdate,
)

router = APIRouter(prefix="/api/v1/knowledge-bases", tags=["knowledge-bases"])


@router.post("", response_model=KnowledgeBaseRead, status_code=status.HTTP_201_CREATED)
def create_kb(
    body: KnowledgeBaseCreate,
    db: Annotated[Session, Depends(get_db)],
):
    return service.create_knowledge_base(db, body)


@router.get("", response_model=list[KnowledgeBaseRead])
def list_kbs(db: Annotated[Session, Depends(get_db)]):
    return service.list_knowledge_bases(db)


@router.get("/{kb_id}", response_model=KnowledgeBaseRead)
def get_kb(kb_id: int, db: Annotated[Session, Depends(get_db)]):
    return service.get_knowledge_base(db, kb_id)


@router.put("/{kb_id}", response_model=KnowledgeBaseRead)
def update_kb(
    kb_id: int,
    body: KnowledgeBaseUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    return service.update_knowledge_base(db, kb_id, body)


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_kb(kb_id: int, db: Annotated[Session, Depends(get_db)]):
    service.delete_knowledge_base(db, kb_id)
