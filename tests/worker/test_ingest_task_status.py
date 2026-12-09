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
def celery_eager():
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield
    celery_app.conf.task_always_eager = False
    celery_app.conf.task_eager_propagates = False


@pytest.fixture
def tenant_env(tmp_path, monkeypatch, celery_eager):
    """Tenant + API key, tmp sqlite, UPLOAD_DIR; Celery runs eagerly."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/ingest.db")
    monkeypatch.setenv("API_KEY_HASH_PEPPER", "test-pepper")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(Config, "UPLOAD_DIR", upload_dir)
    # Avoid loading BGE / hitting Qdrant in eager ingest tests.
    monkeypatch.setattr(
        "rag.core.services.ingest_service.save_to_vector_store",
        lambda documents: None,
    )
    monkeypatch.setattr(
        "rag.core.services.ingest_service.purge_old_versions",
        lambda document_id, current_version, **kwargs: None,
    )

    engine = get_engine(force_new=True)
    init_db(engine)

    api_key = "rag_live_ingest_test_key_aaaaaaaaaaaa"
    with Session(engine) as session:
        tenant = Tenant(name="ingest-tenant")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)
        session.add(
            ApiKey(
                tenant_id=tenant.id,
                name="default",
                key_hash=hash_api_key(api_key),
                prefix=key_prefix(api_key),
            )
        )
        session.commit()
        return {
            "engine": engine,
            "upload_dir": upload_dir,
            "tenant_id": tenant.id,
            "api_key": api_key,
        }


@pytest.fixture
def client(tenant_env):
    with TestClient(app) as c:
        yield c


def test_upload_triggers_eager_ingest_document_ready(client, tenant_env):
    api_key = tenant_env["api_key"]
    engine = tenant_env["engine"]

    kb = client.post(
        "/api/v1/knowledge-bases",
        headers={"Authorization": f"Bearer {api_key}"},
        json={"name": "ingest-kb"},
    )
    assert kb.status_code == 201
    kb_id = kb.json()["id"]

    upload = client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        headers={"Authorization": f"Bearer {api_key}"},
        files={"file": ("notes.md", b"# Notes\n\nBody.\n", "text/markdown")},
    )
    assert upload.status_code == 201
    doc_id = upload.json()["id"]
    # Response reflects create-time state; task runs after commit.
    assert upload.json()["status"] == "pending"

    with Session(engine) as session:
        document = session.get(Document, doc_id)
        assert document is not None
        assert document.status == "ready"

        jobs = list(
            session.exec(select(Job).where(Job.document_id == doc_id)).all()
        )
        assert len(jobs) == 1
        job = jobs[0]
        assert job.type == "ingest"
        assert job.status == "succeeded"
        assert job.progress == 100


def test_ingest_document_status_machine(tenant_env):
    """Direct task call: job pending→running→succeeded, document ready."""
    from rag.core.models.entities import KnowledgeBase
    from rag.worker.tasks import ingest_document

    engine = tenant_env["engine"]
    tenant_id = tenant_env["tenant_id"]
    upload_dir: Path = tenant_env["upload_dir"]

    with Session(engine) as session:
        kb = KnowledgeBase(tenant_id=tenant_id, name="direct-kb")
        session.add(kb)
        session.commit()
        session.refresh(kb)

        doc = Document(
            tenant_id=tenant_id,
            kb_id=kb.id,
            title="direct.md",
            storage_path=f"{tenant_id}/{kb.id}/doc/direct.md",
            status="pending",
        )
        dest = upload_dir / tenant_id / kb.id / "doc"
        dest.mkdir(parents=True)
        (dest / "direct.md").write_text("# Direct\n")
        job = Job(
            tenant_id=tenant_id,
            type="ingest",
            document_id=doc.id,
            status="pending",
            progress=0,
        )
        session.add(doc)
        session.add(job)
        session.commit()
        job_id = job.id
        doc_id = doc.id

    ingest_document.delay(job_id)

    with Session(engine) as session:
        job = session.get(Job, job_id)
        document = session.get(Document, doc_id)
        assert job is not None
        assert document is not None
        assert job.status == "succeeded"
        assert job.progress == 100
        assert job.stage is not None
        assert document.status == "ready"
