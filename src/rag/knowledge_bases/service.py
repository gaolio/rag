# rag/knowledge_bases/service.py
# 知识库业务逻辑

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from rag.knowledge_bases.schemas import KnowledgeBaseCreate, KnowledgeBaseUpdate
from rag.models.knowledge_base import KnowledgeBase


def create_knowledge_base(db: Session, data: KnowledgeBaseCreate) -> KnowledgeBase:
    """创建知识库；名称冲突返回 409。"""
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
    """按 id 升序列出全部知识库。"""
    stmt = select(KnowledgeBase).order_by(KnowledgeBase.id)
    return list(db.scalars(stmt).all())


def get_knowledge_base(db: Session, kb_id: int) -> KnowledgeBase:
    """按 id 获取知识库；不存在返回 404。"""
    kb = db.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return kb


def update_knowledge_base(
    db: Session, kb_id: int, data: KnowledgeBaseUpdate
) -> KnowledgeBase:
    """更新知识库；名称冲突返回 409。"""
    kb = get_knowledge_base(db, kb_id)
    # 只更新请求里显式传入的字段
    payload = data.model_dump(exclude_unset=True)
    for key, value in payload.items():
        setattr(kb, key, value)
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


def delete_knowledge_base(db: Session, kb_id: int) -> None:
    """
    物理删除知识库。
    若仍有分类或文档，返回 409，避免误删。
    """
    from rag.models.document import Document
    from rag.models.knowledge_category import KnowledgeCategory

    kb = get_knowledge_base(db, kb_id)

    # 有分类则禁止删除
    has_categories = db.scalar(
        select(KnowledgeCategory.id)
        .where(KnowledgeCategory.knowledge_base_id == kb_id)
        .limit(1)
    )
    if has_categories is not None:
        raise HTTPException(
            status_code=409,
            detail="Knowledge base has categories; delete them first",
        )

    # 有文档则禁止删除
    has_docs = db.scalar(
        select(Document.id).where(Document.knowledge_base_id == kb_id).limit(1)
    )
    if has_docs is not None:
        raise HTTPException(
            status_code=409,
            detail="Knowledge base has documents; delete them first",
        )

    db.delete(kb)
    db.commit()
