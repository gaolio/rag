from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from rag.core.auth.api_key import hash_api_key, key_prefix
from rag.core.db import get_engine, init_db
from rag.core.models.entities import ApiKey, Document, Job, Tenant
from rag.main import app
from rag.utils.config import Config
from rag.worker.celery_app import celery_app


@pytest.fixture
def two_tenants(tmp_path, monkeypatch):
    """Two tenants with API keys, tmp sqlite, and UPLOAD_DIR under tmp_path."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/lifecycle.db")
    monkeypatch.setenv("API_KEY_HASH_PEPPER", "test-pepper")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(Config, "UPLOAD_DIR", upload_dir)
    monkeypatch.setattr(
        "rag.core.services.document_service.ingest_document.delay",
        lambda job_id: None,
    )
    # raising=False until delete_document is wired on the service module.
    monkeypatch.setattr(
        "rag.core.services.document_service.delete_document",
        type("TaskStub", (), {"delay": staticmethod(lambda job_id: None)})(),
        raising=False,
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


def _create_kb(client: TestClient, api_key: str, name: str = "lifecycle-kb") -> str:
    resp = client.post(
        "/api/v1/knowledge-bases",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"name": name},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def _upload_doc(
    client: TestClient, api_key: str, kb_id: str, name: str = "readme.md", body: bytes = b"# v1\n"
) -> dict:
    resp = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        headers={"Authorization": f"Bearer {api_key}"},
        files={"file": (name, body, "text/markdown")},
    )
    assert resp.status_code == 201
    return resp.json()


def test_reupload_bumps_version_and_enqueues_ingest(client, two_tenants):
    key_a = two_tenants["key_a"]
    engine = two_tenants["engine"]
    upload_dir: Path = two_tenants["upload_dir"]
    tenant_a_id = two_tenants["tenant_a_id"]

    kb_id = _create_kb(client, key_a)
    doc = _upload_doc(client, key_a, kb_id)
    doc_id = doc["id"]
    assert doc["version"] == 1

    # Mark ready so reupload is allowed (not indexing).
    with Session(engine) as session:
        document = session.get(Document, doc_id)
        assert document is not None
        document.status = "ready"
        session.add(document)
        session.commit()

    new_content = b"# v2 reupload\n"
    reupload = client.post(
        f"/api/v1/documents/{doc_id}/reupload",
        headers={"Authorization": f"Bearer {key_a}"},
        files={"file": ("readme.md", new_content, "text/markdown")},
    )
    assert reupload.status_code == 200
    body = reupload.json()
    assert body["id"] == doc_id
    assert body["version"] == 2
    assert body["status"] == "pending"
    assert body["checksum"]

    stored = upload_dir / tenant_a_id / kb_id / doc_id / "readme.md"
    assert stored.read_bytes() == new_content

    with Session(engine) as session:
        jobs = list(
            session.exec(
                select(Job).where(
                    Job.document_id == doc_id,
                    Job.type == "ingest",
                )
            ).all()
        )
        assert len(jobs) == 2
        assert any(j.status == "pending" and j.progress == 0 for j in jobs)


def test_reupload_returns_409_when_indexing(client, two_tenants):
    key_a = two_tenants["key_a"]
    engine = two_tenants["engine"]

    kb_id = _create_kb(client, key_a)
    doc = _upload_doc(client, key_a, kb_id)
    doc_id = doc["id"]

    with Session(engine) as session:
        document = session.get(Document, doc_id)
        assert document is not None
        document.status = "indexing"
        session.add(document)
        session.commit()

    resp = client.post(
        f"/api/v1/documents/{doc_id}/reupload",
        headers={"Authorization": f"Bearer {key_a}"},
        files={"file": ("readme.md", b"# conflict\n", "text/markdown")},
    )
    assert resp.status_code == 409


def test_reupload_tenant_scoped(client, two_tenants):
    key_a = two_tenants["key_a"]
    key_b = two_tenants["key_b"]

    kb_id = _create_kb(client, key_a)
    doc = _upload_doc(client, key_a, kb_id)

    denied = client.post(
        f"/api/v1/documents/{doc['id']}/reupload",
        headers={"Authorization": f"Bearer {key_b}"},
        files={"file": ("readme.md", b"# other\n", "text/markdown")},
    )
    assert denied.status_code == 404


def test_delete_soft_deletes_and_enqueues_delete_job(client, two_tenants):
    key_a = two_tenants["key_a"]
    engine = two_tenants["engine"]

    kb_id = _create_kb(client, key_a)
    doc = _upload_doc(client, key_a, kb_id)
    doc_id = doc["id"]

    deleted = client.delete(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["status"] == "deleted"
    assert deleted.json()["id"] == doc_id

    with Session(engine) as session:
        document = session.get(Document, doc_id)
        assert document is not None
        assert document.status == "deleted"

        jobs = list(
            session.exec(
                select(Job).where(
                    Job.document_id == doc_id,
                    Job.type == "delete",
                )
            ).all()
        )
        assert len(jobs) == 1
        assert jobs[0].status == "pending"
        assert jobs[0].tenant_id == two_tenants["tenant_a_id"]


def test_delete_tenant_scoped(client, two_tenants):
    key_a = two_tenants["key_a"]
    key_b = two_tenants["key_b"]

    kb_id = _create_kb(client, key_a)
    doc = _upload_doc(client, key_a, kb_id)

    denied = client.delete(
        f"/api/v1/documents/{doc['id']}",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert denied.status_code == 404


def test_delete_task_removes_vector_points(two_tenants, monkeypatch):
    """delete_document Celery task calls delete_document_points then succeeds."""
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True

    deleted_ids: list[str] = []

    def _fake_delete(document_id: str, **kwargs):
        deleted_ids.append(document_id)

    monkeypatch.setattr(
        "rag.worker.tasks.delete_document_points",
        _fake_delete,
        raising=False,
    )

    engine = two_tenants["engine"]
    tenant_a_id = two_tenants["tenant_a_id"]

    with Session(engine) as session:
        document = Document(
            tenant_id=tenant_a_id,
            kb_id="kb-1",
            title="gone.md",
            source_type="upload",
            storage_path=f"{tenant_a_id}/kb-1/doc/gone.md",
            version=1,
            status="ready",
        )
        session.add(document)
        session.commit()
        session.refresh(document)
        doc_id = document.id

        job = Job(
            tenant_id=tenant_a_id,
            type="delete",
            document_id=doc_id,
            status="pending",
            progress=0,
        )
        session.add(job)
        session.commit()
        session.refresh(job)
        job_id = job.id

    from rag.worker.tasks import delete_document

    delete_document.delay(job_id)

    assert deleted_ids == [doc_id]

    with Session(engine) as session:
        job = session.get(Job, job_id)
        assert job is not None
        assert job.status == "succeeded"
        assert job.progress == 100

    celery_app.conf.task_always_eager = False
    celery_app.conf.task_eager_propagates = False


def test_get_job_tenant_scoped(client, two_tenants):
    key_a = two_tenants["key_a"]
    key_b = two_tenants["key_b"]
    engine = two_tenants["engine"]

    kb_id = _create_kb(client, key_a)
    doc = _upload_doc(client, key_a, kb_id)

    with Session(engine) as session:
        jobs = list(
            session.exec(select(Job).where(Job.document_id == doc["id"])).all()
        )
        assert len(jobs) == 1
        job_id = jobs[0].id

    got = client.get(
        f"/api/v1/jobs/{job_id}",
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert got.status_code == 200
    body = got.json()
    assert body["id"] == job_id
    assert body["tenant_id"] == two_tenants["tenant_a_id"]
    assert body["type"] == "ingest"
    assert body["document_id"] == doc["id"]
    assert body["status"] == "pending"
    assert body["progress"] == 0

    denied = client.get(
        f"/api/v1/jobs/{job_id}",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert denied.status_code == 404
