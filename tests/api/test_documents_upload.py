from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from rag.core.auth.api_key import hash_api_key, key_prefix
from rag.core.db import get_engine, init_db
from rag.core.models.entities import ApiKey, Job, KnowledgeBase, Tenant
from rag.main import app
from rag.utils.config import Config


@pytest.fixture
def two_tenants(tmp_path, monkeypatch):
    """Two tenants with API keys, tmp sqlite, and UPLOAD_DIR under tmp_path."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/docs_api.db")
    monkeypatch.setenv("API_KEY_HASH_PEPPER", "test-pepper")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(Config, "UPLOAD_DIR", upload_dir)
    # Keep upload API tests focused on persistence; ingest is covered in worker tests.
    monkeypatch.setattr(
        "rag.core.services.document_service.ingest_document.delay",
        lambda job_id: None,
    )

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
            "upload_dir": upload_dir,
            "tenant_a_id": tenant_a.id,
            "tenant_b_id": tenant_b.id,
            "key_a": key_a,
            "key_b": key_b,
        }


@pytest.fixture
def client(two_tenants):
    with TestClient(app) as c:
        yield c


def _create_kb(client: TestClient, api_key: str, name: str = "docs-kb") -> str:
    resp = client.post(
        "/api/v1/knowledge-bases",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"name": name},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_upload_markdown_creates_file_document_and_job(client, two_tenants):
    key_a = two_tenants["key_a"]
    tenant_a_id = two_tenants["tenant_a_id"]
    upload_dir: Path = two_tenants["upload_dir"]
    engine = two_tenants["engine"]

    kb_id = _create_kb(client, key_a)
    content = b"# Hello\n\nUpload me.\n"

    upload = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        headers={"Authorization": f"Bearer {key_a}"},
        files={"file": ("readme.md", content, "text/markdown")},
    )
    assert upload.status_code == 201
    body = upload.json()
    assert body["tenant_id"] == tenant_a_id
    assert body["kb_id"] == kb_id
    assert body["status"] == "pending"
    assert body["source_type"] == "upload"
    assert body["version"] == 1
    assert body["title"] == "readme.md"
    assert body["checksum"]
    assert "id" in body
    doc_id = body["id"]

    stored = upload_dir / tenant_a_id / kb_id / doc_id
    assert stored.is_dir()
    files = list(stored.iterdir())
    assert len(files) == 1
    assert files[0].name == "readme.md"
    assert files[0].read_bytes() == content
    assert body["storage_path"].endswith(f"{tenant_a_id}/{kb_id}/{doc_id}/readme.md")

    with Session(engine) as session:
        jobs = list(
            session.exec(select(Job).where(Job.document_id == doc_id)).all()
        )
        assert len(jobs) == 1
        job = jobs[0]
        assert job.tenant_id == tenant_a_id
        assert job.type == "ingest"
        assert job.status == "pending"
        assert job.progress == 0
        assert job.celery_task_id is None


def test_upload_rejects_non_md_pdf(client, two_tenants):
    key_a = two_tenants["key_a"]
    kb_id = _create_kb(client, key_a)

    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        headers={"Authorization": f"Bearer {key_a}"},
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )
    assert resp.status_code == 400


def test_upload_rejects_kb_from_other_tenant(client, two_tenants):
    key_a = two_tenants["key_a"]
    key_b = two_tenants["key_b"]
    kb_a = _create_kb(client, key_a)

    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_a}/documents",
        headers={"Authorization": f"Bearer {key_b}"},
        files={"file": ("readme.md", b"# x\n", "text/markdown")},
    )
    assert resp.status_code == 404


def test_get_document_tenant_scoped(client, two_tenants):
    key_a = two_tenants["key_a"]
    key_b = two_tenants["key_b"]
    kb_id = _create_kb(client, key_a)

    upload = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        headers={"Authorization": f"Bearer {key_a}"},
        files={"file": ("guide.md", b"# Guide\n", "text/markdown")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["id"]

    got = client.get(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert got.status_code == 200
    assert got.json()["id"] == doc_id
    assert got.json()["status"] == "pending"

    denied = client.get(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert denied.status_code == 404
