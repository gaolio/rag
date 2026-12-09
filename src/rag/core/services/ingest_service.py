from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from langchain_core.documents import Document as LCDocument
from sqlmodel import Session

from rag.chunk.markdown import load_markdown_file, split_markdown_content
from rag.chunk.pdf import load_and_split_pdf
from rag.core.models.entities import Document, Job
from rag.utils.config import Config

_MD_TYPES = {"text/markdown", "text/x-markdown", "text/plain"}
_PDF_TYPES = {"application/pdf"}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _resolve_storage_path(storage_path: str) -> Path:
    return Config.resolve_path(Config.UPLOAD_DIR) / storage_path


def _update_job(
    session: Session,
    job: Job,
    *,
    stage: str,
    progress: int,
) -> None:
    job.stage = stage
    job.progress = progress
    job.updated_at = _utcnow()
    session.add(job)
    session.commit()
    session.refresh(job)


def _guess_kind(document: Document) -> str:
    ct = (document.content_type or "").lower().strip()
    path = Path(document.storage_path)
    suffix = path.suffix.lower()

    if ct in _PDF_TYPES or suffix == ".pdf":
        return "pdf"
    if ct in _MD_TYPES or suffix in {".md", ".markdown"}:
        return "md"
    if suffix == ".pdf":
        return "pdf"
    if suffix in {".md", ".markdown"}:
        return "md"
    raise ValueError(
        f"Unsupported content_type={document.content_type!r} "
        f"for document {document.id}"
    )


def _parse_and_split(document: Document) -> list[LCDocument]:
    path = _resolve_storage_path(document.storage_path)
    if not path.exists():
        raise FileNotFoundError(f"Document file not found: {path}")

    kind = _guess_kind(document)
    if kind == "pdf":
        return load_and_split_pdf(path)

    text = load_markdown_file(path)
    chunks = split_markdown_content(text)
    for chunk in chunks:
        chunk.metadata.setdefault("source", str(path))
    return chunks


def run_parse_split(session: Session, job_id: str) -> list[LCDocument]:
    """Load document for job, parse + split, update job stages. No vector upsert."""
    job = session.get(Job, job_id)
    if job is None:
        raise ValueError(f"Job not found: {job_id}")
    if not job.document_id:
        raise ValueError(f"Job {job_id} has no document_id")

    document = session.get(Document, job.document_id)
    if document is None:
        raise ValueError(f"Document not found: {job.document_id}")

    document.status = "indexing"
    document.updated_at = _utcnow()
    session.add(document)

    _update_job(session, job, stage="parse", progress=20)

    chunks = _parse_and_split(document)

    _update_job(session, job, stage="split", progress=50)

    return chunks
