from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from rag.core.auth.api_key import hash_api_key, key_prefix
from rag.core.db import get_engine, init_db
from rag.core.models.entities import ApiKey, Tenant
from rag.main import app


@pytest.fixture
def two_tenants(tmp_path, monkeypatch):
    """Two tenants with API keys sharing a fresh sqlite DB."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/kb_api.db")
    monkeypatch.setenv("API_KEY_HASH_PEPPER", "test-pepper")
    engine = get_engine(force_new=True)
    init_db(engine)

    key_a = "rag_live_tenant_a_key_aaaaaaaaaaaaaaaa"
    key_b = "rag_live_tenant_b_key_bbbbbbbbbbbbbbbb"

    with Session(engine) as session:
        tenant_a = Tenant(name="tenant-a")
        tenant_b = Tenant(name="tenant-b")
        session.add(tenant_a)
        session.add(tenant_b)
        session.commit()
        session.refresh(tenant_a)
        session.refresh(tenant_b)

        session.add(
            ApiKey(
                tenant_id=tenant_a.id,
                name="a-default",
                key_hash=hash_api_key(key_a),
                prefix=key_prefix(key_a),
            )
        )
        session.add(
            ApiKey(
                tenant_id=tenant_b.id,
                name="b-default",
                key_hash=hash_api_key(key_b),
                prefix=key_prefix(key_b),
            )
        )
        session.commit()

        return {
            "engine": engine,
            "tenant_a_id": tenant_a.id,
            "tenant_b_id": tenant_b.id,
            "key_a": key_a,
            "key_b": key_b,
        }


@pytest.fixture
def client(two_tenants):
    """TestClient; app lifespan init_db uses same DATABASE_URL."""
    with TestClient(app) as c:
        yield c


def test_create_and_list_knowledge_bases_tenant_scoped(client, two_tenants):
    key_a = two_tenants["key_a"]
    key_b = two_tenants["key_b"]
    tenant_a_id = two_tenants["tenant_a_id"]

    create = client.post(
        "/api/v1/knowledge-bases",
        headers={"Authorization": f"Bearer {key_a}"},
        json={"name": "product-docs", "description": "Product KB"},
    )
    assert create.status_code == 201
    body = create.json()
    assert body["name"] == "product-docs"
    assert body["description"] == "Product KB"
    assert body["tenant_id"] == tenant_a_id
    assert body["status"] == "active"
    assert "id" in body
    assert "created_at" in body

    listed_a = client.get(
        "/api/v1/knowledge-bases",
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert listed_a.status_code == 200
    items_a = listed_a.json()
    assert isinstance(items_a, list)
    assert len(items_a) == 1
    assert items_a[0]["id"] == body["id"]
    assert items_a[0]["name"] == "product-docs"

    listed_b = client.get(
        "/api/v1/knowledge-bases",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert listed_b.status_code == 200
    assert listed_b.json() == []
