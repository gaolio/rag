from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from langchain_core.documents import Document as LCDocument
from sqlmodel import Session

from rag.chunk.markdown import load_markdown_file, split_markdown_content
from rag.chunk.pdf import load_and_split_pdf
from rag.core.models.entities import Document, Job
from rag.store.vector_store import purge_old_versions, save_to_vector_store
from rag.utils.config import Config

_MD_TYPES = {"text/markdown", "text/x-markdown", "text/plain"}
_PDF_TYPES = {"application/pdf"}


def _utcnow() -> datetime:
    """返回当前 UTC 时间。"""
    return datetime.now(UTC)


def _resolve_storage_path(storage_path: str) -> Path:
    """将相对 storage_path 解析为 UPLOAD_DIR 下的绝对路径。"""
    return Config.resolve_path(Config.UPLOAD_DIR) / storage_path


def _update_job(
    session: Session,
    job: Job,
    *,
    stage: str,
    progress: int,
) -> None:
    """更新 Job 的 stage/progress 并提交。"""
    job.stage = stage
    job.progress = progress
    job.updated_at = _utcnow()
    session.add(job)
    session.commit()
    session.refresh(job)


def _guess_kind(document: Document) -> str:
    """根据 content_type 或后缀判断文档类型（md/pdf）。"""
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
    """读取文档文件并切分为 LangChain Document 列表。"""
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


def _enrich_chunks_for_document(
    chunks: list[LCDocument],
    document: Document,
) -> list[LCDocument]:
    """为 chunk 附加 tenant/kb/document/version/chunk 身份元数据。"""
    enriched: list[LCDocument] = []
    for index, chunk in enumerate(chunks):
        meta = dict(chunk.metadata or {})
        meta.update(
            {
                "tenant_id": document.tenant_id,
                "kb_id": document.kb_id,
                "document_id": document.id,
                "version": document.version,
                "chunk_index": index,
                "chunk_id": f"{document.id}:{index}",
            }
        )
        enriched.append(
            LCDocument(page_content=chunk.page_content, metadata=meta)
        )
    return enriched


def run_parse_split(session: Session, job_id: str) -> list[LCDocument]:
    """加载 Job 对应文档并完成解析切分，更新阶段；不做向量写入。"""
    job = session.get(Job, job_id)
    if job is None:
        raise ValueError(f"Job not found: {job_id}")
    if not job.document_id:
        raise ValueError(f"Job {job_id} has no document_id")

    document = session.get(Document, job.document_id)
    if document is None:
        raise ValueError(f"Document not found: {job.document_id}")
    if document.status == "deleted":
        raise ValueError(f"Document {job.document_id} is deleted; skip ingest")

    document.status = "indexing"
    document.updated_at = _utcnow()
    session.add(document)

    _update_job(session, job, stage="parse", progress=20)

    chunks = _parse_and_split(document)

    _update_job(session, job, stage="split", progress=50)

    return chunks


def run_ingest(session: Session, job_id: str) -> list[LCDocument]:
    """解析切分后执行嵌入、upsert，并清理旧版本向量。"""
    chunks = run_parse_split(session, job_id)

    job = session.get(Job, job_id)
    if job is None or not job.document_id:
        raise ValueError(f"Job not found or missing document_id: {job_id}")

    document = session.get(Document, job.document_id)
    if document is None:
        raise ValueError(f"Document not found: {job.document_id}")
    if document.status == "deleted":
        raise ValueError(f"Document {job.document_id} is deleted; skip ingest")

    enriched = _enrich_chunks_for_document(chunks, document)

    _update_job(session, job, stage="embed", progress=70)
    save_to_vector_store(enriched)

    _update_job(session, job, stage="upsert", progress=85)
    purge_old_versions(document.id, document.version)

    _update_job(session, job, stage="purge", progress=95)
    return enriched
