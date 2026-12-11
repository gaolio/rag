from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from rag.categories.schemas import CategoryCreate
from rag.models.knowledge_base import KnowledgeBase
from rag.models.knowledge_category import KnowledgeCategory


def _get_category_or_404(db: Session, category_id: int) -> KnowledgeCategory:
    category = db.get(KnowledgeCategory, category_id)
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )
    return category


def _assert_kb_exists(db: Session, knowledge_base_id: int) -> None:
    if db.get(KnowledgeBase, knowledge_base_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found",
        )


def _assert_parent_valid(
    db: Session, knowledge_base_id: int, parent_id: int | None
) -> None:
    if parent_id is None:
        return
    parent = _get_category_or_404(db, parent_id)
    if parent.knowledge_base_id != knowledge_base_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Parent category must belong to the same knowledge base",
        )
    if parent.parent_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Max category depth is 2; parent must be a level-1 category",
        )


def _assert_sibling_name_unique(
    db: Session,
    knowledge_base_id: int,
    parent_id: int | None,
    name: str,
    exclude_id: int | None = None,
) -> None:
    stmt = select(KnowledgeCategory.id).where(
        KnowledgeCategory.knowledge_base_id == knowledge_base_id,
        KnowledgeCategory.parent_id == parent_id,
        KnowledgeCategory.name == name,
    )
    if exclude_id is not None:
        stmt = stmt.where(KnowledgeCategory.id != exclude_id)
    existing = db.scalar(stmt.limit(1))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category name already exists among siblings",
        )


def create_category(db: Session, data: CategoryCreate) -> KnowledgeCategory:
    _assert_kb_exists(db, data.knowledge_base_id)
    _assert_parent_valid(db, data.knowledge_base_id, data.parent_id)
    _assert_sibling_name_unique(
        db, data.knowledge_base_id, data.parent_id, data.name
    )

    category = KnowledgeCategory(
        knowledge_base_id=data.knowledge_base_id,
        name=data.name,
        parent_id=data.parent_id,
        description=data.description,
        sort_order=data.sort_order,
        is_active=data.is_active,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


def get_category(db: Session, category_id: int) -> KnowledgeCategory:
    return _get_category_or_404(db, category_id)
