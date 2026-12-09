from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfWriter
from sqlmodel import Session

from rag.core.db import get_engine, init_db
from rag.core.models.entities import Document, Job, KnowledgeBase, Tenant
from rag.utils.config import Config


def _make_pdf_bytes(text: str) -> bytes:
    """Minimal PDF fixture with extractable text via pypdf."""
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    # pypdf cannot easily embed text glyphs without a font; use annotation
    # as a fallback — prefer PageObject with content stream for real extract.
    from pypdf.generic import (
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
        NumberObject,
        ArrayObject,
    )

    page = writer.pages[0]
    # Simple text content stream (Helvetica is a standard PDF font)
    content = f"BT /F1 12 Tf 50 150 Td ({text}) Tj ET"
    stream = DecodedStreamObject()
    stream.set_data(content.encode("latin-1"))
    page[NameObject("/Contents")] = stream
    resources = DictionaryObject()
    font = DictionaryObject()
    font[NameObject("/Type")] = NameObject("/Font")
    font[NameObject("/Subtype")] = NameObject("/Type1")
    font[NameObject("/BaseFont")] = NameObject("/Helvetica")
    fonts = DictionaryObject()
    fonts[NameObject("/F1")] = font
    resources[NameObject("/Font")] = fonts
    page[NameObject("/Resources")] = resources

    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


@pytest.fixture
def parse_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/parse.db")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(Config, "UPLOAD_DIR", upload_dir)

    engine = get_engine(force_new=True)
    init_db(engine)

    with Session(engine) as session:
        tenant = Tenant(name="parse-tenant")
        session.add(tenant)
        session.commit()
        session.refresh(tenant)
        kb = KnowledgeBase(tenant_id=tenant.id, name="parse-kb")
        session.add(kb)
        session.commit()
        session.refresh(kb)
        return {
            "engine": engine,
            "upload_dir": upload_dir,
            "tenant_id": tenant.id,
            "kb_id": kb.id,
        }


def _create_doc_and_job(
    session: Session,
    *,
    tenant_id: str,
    kb_id: str,
    upload_dir: Path,
    filename: str,
    data: bytes,
    content_type: str,
) -> tuple[str, str]:
    doc = Document(
        tenant_id=tenant_id,
        kb_id=kb_id,
        title=filename,
        storage_path=f"{tenant_id}/{kb_id}/doc/{filename}",
        content_type=content_type,
        status="pending",
    )
    dest = upload_dir / tenant_id / kb_id / "doc"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / filename).write_bytes(data)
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
    session.refresh(job)
    session.refresh(doc)
    return job.id, doc.id


def test_run_parse_split_markdown_yields_chunks_with_metadata(parse_env):
    from rag.core.services.ingest_service import run_parse_split

    engine = parse_env["engine"]
    md = b"# Title\n\n## Section A\n\nAlpha paragraph.\n\n## Section B\n\nBeta paragraph.\n"

    with Session(engine) as session:
        job_id, _ = _create_doc_and_job(
            session,
            tenant_id=parse_env["tenant_id"],
            kb_id=parse_env["kb_id"],
            upload_dir=parse_env["upload_dir"],
            filename="notes.md",
            data=md,
            content_type="text/markdown",
        )

        chunks = run_parse_split(session, job_id)

        assert len(chunks) >= 2
        for chunk in chunks:
            assert chunk.page_content.strip()
            assert isinstance(chunk.metadata, dict)

        job = session.get(Job, job_id)
        assert job is not None
        assert job.stage == "split"
        assert job.progress >= 40


def test_run_parse_split_pdf_yields_text_chunks(parse_env):
    from rag.core.services.ingest_service import run_parse_split

    engine = parse_env["engine"]
    pdf_bytes = _make_pdf_bytes("Hello PDF ingest chunk text")

    with Session(engine) as session:
        job_id, _ = _create_doc_and_job(
            session,
            tenant_id=parse_env["tenant_id"],
            kb_id=parse_env["kb_id"],
            upload_dir=parse_env["upload_dir"],
            filename="sample.pdf",
            data=pdf_bytes,
            content_type="application/pdf",
        )

        chunks = run_parse_split(session, job_id)

        assert len(chunks) >= 1
        joined = " ".join(c.page_content for c in chunks)
        assert "Hello PDF" in joined or "ingest" in joined

        job = session.get(Job, job_id)
        assert job is not None
        assert job.stage == "split"


def test_ingest_document_runs_parse_split_then_ready(parse_env, monkeypatch):
    """Eager task path: real parse/split then document ready (vector ops mocked)."""
    from rag.worker.celery_app import celery_app
    from rag.worker.tasks import ingest_document

    monkeypatch.setattr(
        "rag.core.services.ingest_service.save_to_vector_store",
        lambda documents: None,
    )
    monkeypatch.setattr(
        "rag.core.services.ingest_service.purge_old_versions",
        lambda document_id, current_version, **kwargs: None,
    )

    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True

    engine = parse_env["engine"]
    md = b"# Notes\n\nBody content for ingest.\n"

    try:
        with Session(engine) as session:
            job_id, doc_id = _create_doc_and_job(
                session,
                tenant_id=parse_env["tenant_id"],
                kb_id=parse_env["kb_id"],
                upload_dir=parse_env["upload_dir"],
                filename="notes.md",
                data=md,
                content_type="text/markdown",
            )

        ingest_document.delay(job_id)

        with Session(engine) as session:
            job = session.get(Job, job_id)
            document = session.get(Document, doc_id)
            assert job.status == "succeeded"
            assert job.progress == 100
            assert job.stage == "done"
            assert document.status == "ready"
    finally:
        celery_app.conf.task_always_eager = False
        celery_app.conf.task_eager_propagates = False


def test_run_ingest_calls_upsert_and_purge(parse_env, monkeypatch):
    """Ingest wires enrich → save_to_vector_store → purge_old_versions (mocked)."""
    from rag.core.services.ingest_service import run_ingest

    saved: list = []
    purged: list[tuple] = []

    monkeypatch.setattr(
        "rag.core.services.ingest_service.save_to_vector_store",
        lambda documents: saved.append(list(documents)),
    )
    monkeypatch.setattr(
        "rag.core.services.ingest_service.purge_old_versions",
        lambda document_id, current_version, **kwargs: purged.append(
            (document_id, current_version)
        ),
    )

    engine = parse_env["engine"]
    md = b"# Title\n\n## A\n\nAlpha.\n\n## B\n\nBeta.\n"

    with Session(engine) as session:
        job_id, doc_id = _create_doc_and_job(
            session,
            tenant_id=parse_env["tenant_id"],
            kb_id=parse_env["kb_id"],
            upload_dir=parse_env["upload_dir"],
            filename="notes.md",
            data=md,
            content_type="text/markdown",
        )

        chunks = run_ingest(session, job_id)

        assert len(chunks) >= 1
        assert saved and len(saved[0]) == len(chunks)
        for i, chunk in enumerate(saved[0]):
            assert chunk.metadata["document_id"] == doc_id
            assert chunk.metadata["tenant_id"] == parse_env["tenant_id"]
            assert chunk.metadata["kb_id"] == parse_env["kb_id"]
            assert chunk.metadata["version"] == 1
            assert chunk.metadata["chunk_index"] == i
            assert chunk.metadata["chunk_id"] == f"{doc_id}:{i}"

        assert purged == [(doc_id, 1)]

        job = session.get(Job, job_id)
        assert job is not None
        assert job.stage == "purge"
        assert job.progress >= 90
