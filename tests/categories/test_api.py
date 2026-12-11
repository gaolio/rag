import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from rag.main import app
from rag.models.document import Document
from rag.models.knowledge_base import KnowledgeBase
from rag.models.knowledge_category import KnowledgeCategory


client = TestClient(app)


def _create_kb(db: Session, name: str) -> KnowledgeBase:
    kb = KnowledgeBase(name=name)
    db.add(kb)
    db.commit()
    db.refresh(kb)
    return kb


def _cleanup_kb(db: Session, kb_id: int) -> None:
    db.expire_all()
    db.query(Document).filter(Document.knowledge_base_id == kb_id).delete(
        synchronize_session=False
    )
    db.query(KnowledgeCategory).filter(
        KnowledgeCategory.knowledge_base_id == kb_id,
        KnowledgeCategory.parent_id.isnot(None),
    ).delete(synchronize_session=False)
    db.query(KnowledgeCategory).filter(
        KnowledgeCategory.knowledge_base_id == kb_id
    ).delete(synchronize_session=False)
    db.query(KnowledgeBase).filter(KnowledgeBase.id == kb_id).delete(
        synchronize_session=False
    )
    db.commit()


def test_tree_shape_and_sort(db: Session):
    suffix = uuid.uuid4().hex[:12]
    kb = _create_kb(db, f"tree-kb-{suffix}")
    try:
        l1_b = client.post(
            "/api/v1/knowledge-categories",
            json={
                "knowledge_base_id": kb.id,
                "name": "B-一级",
                "sort_order": 2,
            },
        ).json()
        l1_a = client.post(
            "/api/v1/knowledge-categories",
            json={
                "knowledge_base_id": kb.id,
                "name": "A-一级",
                "sort_order": 1,
            },
        ).json()
        client.post(
            "/api/v1/knowledge-categories",
            json={
                "knowledge_base_id": kb.id,
                "name": "子-后",
                "parent_id": l1_a["id"],
                "sort_order": 2,
            },
        )
        client.post(
            "/api/v1/knowledge-categories",
            json={
                "knowledge_base_id": kb.id,
                "name": "子-前",
                "parent_id": l1_a["id"],
                "sort_order": 1,
            },
        )

        r = client.get(
            "/api/v1/knowledge-categories",
            params={"knowledge_base_id": kb.id},
        )
        assert r.status_code == 200
        tree = r.json()
        assert [n["name"] for n in tree] == ["A-一级", "B-一级"]
        assert [c["name"] for c in tree[0]["children"]] == ["子-前", "子-后"]
        assert tree[1]["children"] == []
        assert l1_b["id"] == tree[1]["id"]
    finally:
        _cleanup_kb(db, kb.id)


def test_update_rename(db: Session):
    suffix = uuid.uuid4().hex[:12]
    kb = _create_kb(db, f"rename-kb-{suffix}")
    try:
        created = client.post(
            "/api/v1/knowledge-categories",
            json={"knowledge_base_id": kb.id, "name": "旧名"},
        ).json()
        r = client.put(
            f"/api/v1/knowledge-categories/{created['id']}",
            json={"name": "新名"},
        )
        assert r.status_code == 200
        assert r.json()["name"] == "新名"
    finally:
        _cleanup_kb(db, kb.id)


def test_reparent_leaf_ok_and_with_children_rejected(db: Session):
    suffix = uuid.uuid4().hex[:12]
    kb = _create_kb(db, f"reparent-kb-{suffix}")
    try:
        l1_a = client.post(
            "/api/v1/knowledge-categories",
            json={"knowledge_base_id": kb.id, "name": "一级A"},
        ).json()
        l1_b = client.post(
            "/api/v1/knowledge-categories",
            json={"knowledge_base_id": kb.id, "name": "一级B"},
        ).json()
        leaf = client.post(
            "/api/v1/knowledge-categories",
            json={
                "knowledge_base_id": kb.id,
                "name": "叶子",
                "parent_id": l1_a["id"],
            },
        ).json()
        parent_with_child = l1_a

        ok = client.put(
            f"/api/v1/knowledge-categories/{leaf['id']}",
            json={"parent_id": l1_b["id"]},
        )
        assert ok.status_code == 200
        assert ok.json()["parent_id"] == l1_b["id"]

        # put leaf back under A so A has children
        client.put(
            f"/api/v1/knowledge-categories/{leaf['id']}",
            json={"parent_id": l1_a["id"]},
        )
        blocked = client.put(
            f"/api/v1/knowledge-categories/{parent_with_child['id']}",
            json={"parent_id": l1_b["id"]},
        )
        assert blocked.status_code == 400
    finally:
        _cleanup_kb(db, kb.id)


def test_delete_with_children_returns_409(db: Session):
    suffix = uuid.uuid4().hex[:12]
    kb = _create_kb(db, f"del-child-kb-{suffix}")
    try:
        l1 = client.post(
            "/api/v1/knowledge-categories",
            json={"knowledge_base_id": kb.id, "name": "有子的一级"},
        ).json()
        client.post(
            "/api/v1/knowledge-categories",
            json={
                "knowledge_base_id": kb.id,
                "name": "子分类",
                "parent_id": l1["id"],
            },
        )
        r = client.delete(f"/api/v1/knowledge-categories/{l1['id']}")
        assert r.status_code == 409
        assert "children" in r.json()["detail"]
    finally:
        _cleanup_kb(db, kb.id)


def test_delete_with_document_returns_409(db: Session):
    suffix = uuid.uuid4().hex[:12]
    kb = _create_kb(db, f"del-doc-kb-{suffix}")
    try:
        cat = client.post(
            "/api/v1/knowledge-categories",
            json={"knowledge_base_id": kb.id, "name": "有文档分类"},
        ).json()
        doc = Document(
            knowledge_base_id=kb.id,
            category_id=cat["id"],
            title="demo",
            original_filename="demo.pdf",
            file_extension="pdf",
            file_size=1,
            file_hash="a" * 64,
            storage_key=f"demo/{suffix}",
        )
        db.add(doc)
        db.commit()

        r = client.delete(f"/api/v1/knowledge-categories/{cat['id']}")
        assert r.status_code == 409
        assert "document" in r.json()["detail"].lower()
    finally:
        _cleanup_kb(db, kb.id)


def test_delete_leaf_returns_204(db: Session):
    suffix = uuid.uuid4().hex[:12]
    kb = _create_kb(db, f"del-leaf-kb-{suffix}")
    try:
        cat = client.post(
            "/api/v1/knowledge-categories",
            json={"knowledge_base_id": kb.id, "name": "可删叶子"},
        ).json()
        r = client.delete(f"/api/v1/knowledge-categories/{cat['id']}")
        assert r.status_code == 204
        get_r = client.get(f"/api/v1/knowledge-categories/{cat['id']}")
        assert get_r.status_code == 404
    finally:
        _cleanup_kb(db, kb.id)
