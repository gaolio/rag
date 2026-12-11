# rag/scripts/seed_express_categories.py
# 初始化「快递运营知识库」及其一二级分类（可重复执行）

from __future__ import annotations

from sqlalchemy import select

from rag.database.connection import SessionLocal
from rag.models.knowledge_base import KnowledgeBase
from rag.models.knowledge_category import KnowledgeCategory

KB_NAME = "快递运营知识库"
KB_DESCRIPTION = "存放快递日常运营相关制度和流程"

# (一级分类名, 二级分类名列表)
TAXONOMY: list[tuple[str, list[str]]] = [
    ("收件揽收", ["上门取件", "揽收规范"]),
    ("仓储管理", ["入库管理", "出库管理"]),
    ("分拣中转", []),
    ("运输配送", []),
    ("异常件处理", []),
]


def _get_or_create_kb(db) -> tuple[KnowledgeBase, bool]:
    """按名称获取或创建知识库；已存在则跳过创建。"""
    existing = db.scalar(
        select(KnowledgeBase).where(KnowledgeBase.name == KB_NAME)
    )
    if existing is not None:
        print(f"KB already exists: id={existing.id} name={KB_NAME}")
        return existing, False

    kb = KnowledgeBase(name=KB_NAME, description=KB_DESCRIPTION, is_active=True)
    db.add(kb)
    db.commit()
    db.refresh(kb)
    print(f"Created KB: id={kb.id} name={KB_NAME}")
    return kb, True


def _find_category(
    db, knowledge_base_id: int, name: str, parent_id: int | None
) -> KnowledgeCategory | None:
    """在同一知识库、同一父节点下按名称查找分类。"""
    return db.scalar(
        select(KnowledgeCategory).where(
            KnowledgeCategory.knowledge_base_id == knowledge_base_id,
            KnowledgeCategory.parent_id == parent_id,
            KnowledgeCategory.name == name,
        )
    )


def _get_or_create_category(
    db,
    knowledge_base_id: int,
    name: str,
    parent_id: int | None,
    sort_order: int,
) -> KnowledgeCategory:
    """获取或创建分类；已存在则直接返回。"""
    existing = _find_category(db, knowledge_base_id, name, parent_id)
    if existing is not None:
        print(
            f"  Category already exists: id={existing.id} "
            f"name={name} parent_id={parent_id}"
        )
        return existing

    category = KnowledgeCategory(
        knowledge_base_id=knowledge_base_id,
        name=name,
        parent_id=parent_id,
        sort_order=sort_order,
        is_active=True,
    )
    db.add(category)
    db.commit()
    db.refresh(category)
    print(
        f"  Created category: id={category.id} "
        f"name={name} parent_id={parent_id}"
    )
    return category


def seed() -> None:
    """写入演示知识库与分类树。"""
    db = SessionLocal()
    try:
        kb, _ = _get_or_create_kb(db)
        for l1_order, (l1_name, children) in enumerate(TAXONOMY):
            l1 = _get_or_create_category(
                db,
                knowledge_base_id=kb.id,
                name=l1_name,
                parent_id=None,
                sort_order=l1_order,
            )
            for l2_order, l2_name in enumerate(children):
                _get_or_create_category(
                    db,
                    knowledge_base_id=kb.id,
                    name=l2_name,
                    parent_id=l1.id,
                    sort_order=l2_order,
                )
        print("Seed complete.")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
