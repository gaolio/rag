import uuid

import pytest
from sqlalchemy.orm import Session

from rag.database.connection import SessionLocal
from rag.models.knowledge_base import KnowledgeBase
from rag.models.knowledge_category import KnowledgeCategory


@pytest.fixture
def db() -> Session:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def unique_suffix() -> str:
    return uuid.uuid4().hex[:12]


@pytest.fixture
def kb(db: Session, unique_suffix: str):
    row = KnowledgeBase(
        name=f"test-cat-kb-{unique_suffix}",
        description="category tests",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    yield row
    db.query(KnowledgeCategory).filter(
        KnowledgeCategory.knowledge_base_id == row.id
    ).delete()
    existing = db.get(KnowledgeBase, row.id)
    if existing is not None:
        db.delete(existing)
    db.commit()


@pytest.fixture
def other_kb(db: Session, unique_suffix: str):
    row = KnowledgeBase(
        name=f"test-cat-kb-other-{unique_suffix}",
        description="other kb",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    yield row
    db.query(KnowledgeCategory).filter(
        KnowledgeCategory.knowledge_base_id == row.id
    ).delete()
    existing = db.get(KnowledgeBase, row.id)
    if existing is not None:
        db.delete(existing)
    db.commit()
