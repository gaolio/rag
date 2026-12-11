# rag/categories/service.py
# 知识分类业务逻辑（最多两级）

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from rag.categories.schemas import (
    CategoryCreate,
    CategoryTreeNode,
    CategoryUpdate,
)
from rag.models.document import Document
from rag.models.knowledge_base import KnowledgeBase
from rag.models.knowledge_category import KnowledgeCategory


def _get_category_or_404(db: Session, category_id: int) -> KnowledgeCategory:
    """按 id 获取分类；不存在返回 404。"""
    category = db.get(KnowledgeCategory, category_id)
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )
    return category


def _assert_kb_exists(db: Session, knowledge_base_id: int) -> None:
    """确认知识库存在。"""
    if db.get(KnowledgeBase, knowledge_base_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Knowledge base not found",
        )


def _assert_parent_valid(
    db: Session, knowledge_base_id: int, parent_id: int | None
) -> None:
    """
    校验父分类：
    - parent_id 为空：一级分类，直接通过
    - 父分类须存在、同属该知识库，且本身是一级（保证最多两级）
    """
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
    """同一知识库、同一父节点下名称不可重复。"""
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
    """创建分类，并校验知识库、父节点深度、兄弟重名。"""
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
    """获取单个分类详情。"""
    return _get_category_or_404(db, category_id)


def list_category_tree(
    db: Session, knowledge_base_id: int
) -> list[CategoryTreeNode]:
    """
    返回指定知识库下的分类树。
    排序：sort_order 升序，再按 id 升序。
    """
    _assert_kb_exists(db, knowledge_base_id)
    rows = db.scalars(
        select(KnowledgeCategory)
        .where(KnowledgeCategory.knowledge_base_id == knowledge_base_id)
        .order_by(KnowledgeCategory.sort_order, KnowledgeCategory.id)
    ).all()

    # 按 parent_id 分组，再递归组装 children
    by_parent: dict[int | None, list[KnowledgeCategory]] = {}
    for row in rows:
        by_parent.setdefault(row.parent_id, []).append(row)

    def build(parent_id: int | None) -> list[CategoryTreeNode]:
        nodes: list[CategoryTreeNode] = []
        for row in by_parent.get(parent_id, []):
            node = CategoryTreeNode.model_validate(row)
            node.children = build(row.id)
            nodes.append(node)
        return nodes

    return build(None)


def _has_children(db: Session, category_id: int) -> bool:
    """是否存在子分类。"""
    child_id = db.scalar(
        select(KnowledgeCategory.id)
        .where(KnowledgeCategory.parent_id == category_id)
        .limit(1)
    )
    return child_id is not None


def update_category(
    db: Session, category_id: int, data: CategoryUpdate
) -> KnowledgeCategory:
    """
    更新分类。
    v1 规则：有子分类时不允许改挂父节点；仅叶子可 reparent。
    """
    category = _get_category_or_404(db, category_id)
    payload = data.model_dump(exclude_unset=True)

    # 变更父节点时做层级与自引用校验
    if "parent_id" in payload and payload["parent_id"] != category.parent_id:
        if _has_children(db, category.id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot reparent a category that has children",
            )
        new_parent_id = payload["parent_id"]
        if new_parent_id == category.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot set parent_id to self",
            )
        _assert_parent_valid(db, category.knowledge_base_id, new_parent_id)

    new_name = payload.get("name", category.name)
    new_parent_id = (
        payload["parent_id"] if "parent_id" in payload else category.parent_id
    )
    # 名称或父节点变化时，检查兄弟节点是否重名
    if new_name != category.name or new_parent_id != category.parent_id:
        _assert_sibling_name_unique(
            db,
            category.knowledge_base_id,
            new_parent_id,
            new_name,
            exclude_id=category.id,
        )

    for key, value in payload.items():
        setattr(category, key, value)

    db.commit()
    db.refresh(category)
    return category


def delete_category(db: Session, category_id: int) -> None:
    """
    物理删除分类。
    有子分类或仍有文档引用时返回 409。
    """
    category = _get_category_or_404(db, category_id)
    if _has_children(db, category_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category has children; delete them first",
        )
    has_docs = db.scalar(
        select(Document.id).where(Document.category_id == category_id).limit(1)
    )
    if has_docs is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category has documents; delete them first",
        )
    db.delete(category)
    db.commit()
