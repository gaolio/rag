import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from rag.database.connection import SessionLocal
from rag.main import app
from rag.models.knowledge_base import KnowledgeBase
from rag.models.knowledge_category import KnowledgeCategory


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db() -> Session:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def unique_name() -> str:
    return f"test-kb-{uuid.uuid4().hex[:12]}"


@pytest.fixture
def created_kb_ids() -> list[int]:
    ids: list[int] = []
    yield ids
    session = SessionLocal()
    try:
        for kb_id in ids:
            session.query(KnowledgeCategory).filter(
                KnowledgeCategory.knowledge_base_id == kb_id
            ).delete()
            kb = session.get(KnowledgeBase, kb_id)
            if kb is not None:
                session.delete(kb)
        session.commit()
    finally:
        session.close()
