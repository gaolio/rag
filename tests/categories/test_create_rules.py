import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from rag.categories.schemas import CategoryCreate
from rag.categories.service import create_category
from rag.models.knowledge_base import KnowledgeBase


def test_create_l1_with_null_parent(db: Session, kb: KnowledgeBase):
    cat = create_category(
        db,
        CategoryCreate(knowledge_base_id=kb.id, name="收件揽收", parent_id=None),
    )
    assert cat.id is not None
    assert cat.parent_id is None
    assert cat.knowledge_base_id == kb.id


def test_create_l2_under_l1_same_kb(db: Session, kb: KnowledgeBase):
    l1 = create_category(
        db,
        CategoryCreate(knowledge_base_id=kb.id, name="仓储管理", parent_id=None),
    )
    l2 = create_category(
        db,
        CategoryCreate(
            knowledge_base_id=kb.id,
            name="入库管理",
            parent_id=l1.id,
        ),
    )
    assert l2.parent_id == l1.id


def test_create_l2_under_l2_rejected(db: Session, kb: KnowledgeBase):
    l1 = create_category(
        db,
        CategoryCreate(knowledge_base_id=kb.id, name="仓储管理", parent_id=None),
    )
    l2 = create_category(
        db,
        CategoryCreate(
            knowledge_base_id=kb.id,
            name="入库管理",
            parent_id=l1.id,
        ),
    )
    with pytest.raises(HTTPException) as exc:
        create_category(
            db,
            CategoryCreate(
                knowledge_base_id=kb.id,
                name="再下层",
                parent_id=l2.id,
            ),
        )
    assert exc.value.status_code == 400


def test_create_l2_parent_in_other_kb_rejected(
    db: Session, kb: KnowledgeBase, other_kb: KnowledgeBase
):
    parent = create_category(
        db,
        CategoryCreate(
            knowledge_base_id=other_kb.id,
            name="其他库一级",
            parent_id=None,
        ),
    )
    with pytest.raises(HTTPException) as exc:
        create_category(
            db,
            CategoryCreate(
                knowledge_base_id=kb.id,
                name="跨库子分类",
                parent_id=parent.id,
            ),
        )
    assert exc.value.status_code == 400


def test_sibling_duplicate_name_rejected(db: Session, kb: KnowledgeBase):
    create_category(
        db,
        CategoryCreate(knowledge_base_id=kb.id, name="异常件处理", parent_id=None),
    )
    with pytest.raises(HTTPException) as exc:
        create_category(
            db,
            CategoryCreate(
                knowledge_base_id=kb.id,
                name="异常件处理",
                parent_id=None,
            ),
        )
    assert exc.value.status_code == 409


def test_missing_kb_returns_404(db: Session):
    with pytest.raises(HTTPException) as exc:
        create_category(
            db,
            CategoryCreate(
                knowledge_base_id=999999999,
                name="不存在的库",
                parent_id=None,
            ),
        )
    assert exc.value.status_code == 404
