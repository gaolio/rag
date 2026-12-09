from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session

from rag.core.db import get_engine
from rag.core.models.entities import Document, Job
from rag.core.obs.langfuse import get_tracer
from rag.core.services.ingest_service import run_ingest
from rag.store.vector_store import delete_document_points
from rag.worker.celery_app import celery_app


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@celery_app.task(bind=True, name="rag.worker.tasks.ingest_document")
def ingest_document(self, job_id: str) -> None:
    """Parse/split, embed+upsert+purge, then mark job succeeded and document ready."""
    tracer = get_tracer()
    with tracer.trace(
        "ingest_document",
        input={"job_id": job_id},
        metadata={"job_id": job_id},
    ) as root:
        with Session(get_engine()) as session:
            job = session.get(Job, job_id)
            if job is None:
                root.update(output={"status": "missing_job"})
                tracer.flush()
                return

            metadata = {
                "job_id": job_id,
                "tenant_id": job.tenant_id,
                "document_id": job.document_id,
            }
            root.update(metadata=metadata)

            job.status = "running"
            job.progress = 10
            job.stage = "parse"
            job.attempts = (job.attempts or 0) + 1
            job.celery_task_id = getattr(self.request, "id", None)
            job.updated_at = _utcnow()
            session.add(job)
            session.commit()

            try:
                run_ingest(session, job_id)

                job = session.get(Job, job_id)
                if job is None:
                    root.update(output={"status": "missing_job_after_ingest"})
                    tracer.flush()
                    return

                if job.document_id:
                    document = session.get(Document, job.document_id)
                    if document is not None:
                        document.status = "ready"
                        document.error_message = None
                        document.updated_at = _utcnow()
                        session.add(document)

                job.status = "succeeded"
                job.progress = 100
                job.stage = "done"
                job.error = None
                job.updated_at = _utcnow()
                session.add(job)
                session.commit()
                root.update(output={"status": "succeeded", "job_id": job_id})
            except Exception as exc:
                job = session.get(Job, job_id)
                if job is not None:
                    job.status = "failed"
                    job.error = str(exc)
                    job.updated_at = _utcnow()
                    session.add(job)
                    if job.document_id:
                        document = session.get(Document, job.document_id)
                        if document is not None:
                            document.status = "failed"
                            document.error_message = str(exc)
                            document.updated_at = _utcnow()
                            session.add(document)
                    session.commit()
                root.update(output={"status": "failed", "error": str(exc)})
                tracer.flush()
                raise
    tracer.flush()


@celery_app.task(bind=True, name="rag.worker.tasks.delete_document")
def delete_document(self, job_id: str) -> None:
    """Remove Qdrant points for a soft-deleted document, then mark job succeeded."""
    with Session(get_engine()) as session:
        job = session.get(Job, job_id)
        if job is None:
            return

        job.status = "running"
        job.progress = 10
        job.stage = "delete_points"
        job.attempts = (job.attempts or 0) + 1
        job.celery_task_id = getattr(self.request, "id", None)
        job.updated_at = _utcnow()
        session.add(job)
        session.commit()

        try:
            if not job.document_id:
                raise ValueError("delete job missing document_id")

            delete_document_points(job.document_id)

            job = session.get(Job, job_id)
            if job is None:
                return

            job.status = "succeeded"
            job.progress = 100
            job.stage = "done"
            job.error = None
            job.updated_at = _utcnow()
            session.add(job)
            session.commit()
        except Exception as exc:
            job = session.get(Job, job_id)
            if job is not None:
                job.status = "failed"
                job.error = str(exc)
                job.updated_at = _utcnow()
                session.add(job)
                session.commit()
            raise
