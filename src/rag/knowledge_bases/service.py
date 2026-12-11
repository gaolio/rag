from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from rag.knowledge_bases.schemas import KnowledgeBaseCreate, KnowledgeBaseUpdate
from rag.models.knowledge_base import KnowledgeBase


def create_knowledge_base(db: Session, data: KnowledgeBaseCreate) -> KnowledgeBase:
    kb = KnowledgeBase(
        name=data.name,
        description=data.description,
        is_active=data.is_active,
    )
    db.add(kb)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Knowledge base name already exists",
        )
    db.refresh(kb)
    return kb


def list_knowledge_bases(db: Session) -> list[KnowledgeBase]:
    stmt = select(KnowledgeBase).order_by(KnowledgeBase.id)
    return list(db.scalars(stmt).all())
