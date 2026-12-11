from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from rag.models.knowledge_category import KnowledgeCategory


def test_create_returns_201(
    client: TestClient, unique_name: str, created_kb_ids: list[int]
):
    r = client.post(
        "/api/v1/knowledge-bases",
        json={"name": unique_name, "description": "demo"},
    )
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == unique_name
    assert body["description"] == "demo"
    assert body["is_active"] is True
    assert "id" in body
    created_kb_ids.append(body["id"])


def test_list_contains_created(
    client: TestClient, unique_name: str, created_kb_ids: list[int]
):
    created = client.post(
        "/api/v1/knowledge-bases",
        json={"name": unique_name},
    ).json()
    created_kb_ids.append(created["id"])

    r = client.get("/api/v1/knowledge-bases")
    assert r.status_code == 200
    ids = [item["id"] for item in r.json()]
    assert created["id"] in ids


def test_get_404_for_missing(client: TestClient):
    r = client.get("/api/v1/knowledge-bases/999999999")
    assert r.status_code == 404


def test_update_name(
    client: TestClient, unique_name: str, created_kb_ids: list[int]
):
    created = client.post(
        "/api/v1/knowledge-bases",
        json={"name": unique_name},
    ).json()
    created_kb_ids.append(created["id"])

    new_name = f"{unique_name}-updated"
    r = client.put(
        f"/api/v1/knowledge-bases/{created['id']}",
        json={"name": new_name},
    )
    assert r.status_code == 200
    assert r.json()["name"] == new_name


def test_duplicate_name_returns_409(
    client: TestClient, unique_name: str, created_kb_ids: list[int]
):
    first = client.post(
        "/api/v1/knowledge-bases",
        json={"name": unique_name},
    ).json()
    created_kb_ids.append(first["id"])

    r = client.post(
        "/api/v1/knowledge-bases",
        json={"name": unique_name},
    )
    assert r.status_code == 409


def test_delete_empty_kb_returns_204(
    client: TestClient, unique_name: str, created_kb_ids: list[int]
):
    created = client.post(
        "/api/v1/knowledge-bases",
        json={"name": unique_name},
    ).json()
    kb_id = created["id"]

    r = client.delete(f"/api/v1/knowledge-bases/{kb_id}")
    assert r.status_code == 204

    get_r = client.get(f"/api/v1/knowledge-bases/{kb_id}")
    assert get_r.status_code == 404


def test_delete_kb_with_category_returns_409(
    client: TestClient,
    db: Session,
    unique_name: str,
    created_kb_ids: list[int],
):
    created = client.post(
        "/api/v1/knowledge-bases",
        json={"name": unique_name},
    ).json()
    kb_id = created["id"]
    created_kb_ids.append(kb_id)

    category = KnowledgeCategory(
        knowledge_base_id=kb_id,
        name="l1",
        parent_id=None,
    )
    db.add(category)
    db.commit()

    r = client.delete(f"/api/v1/knowledge-bases/{kb_id}")
    assert r.status_code == 409
    assert "categories" in r.json()["detail"]
