from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session

from rag.core.db import get_engine
from rag.core.models.entities import Document, Job
from rag.core.services.ingest_service import run_parse_split
from rag.worker.celery_app import celery_app


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


@celery_app.task(bind=True, name="rag.worker.tasks.ingest_document")
def ingest_document(self, job_id: str) -> None:
    """Parse/split document then mark job succeeded and document ready (no Qdrant yet)."""
    with Session(get_engine()) as session:
        job = session.get(Job, job_id)
        if job is None:
            return

        job.status = "running"
        job.progress = 10
        job.stage = "parse"
        job.attempts = (job.attempts or 0) + 1
        job.celery_task_id = getattr(self.request, "id", None)
        job.updated_at = _utcnow()
        session.add(job)
        session.commit()

        try:
            # Real parse + split; vector upsert arrives in a later task.
            run_parse_split(session, job_id)

            job = session.get(Job, job_id)
            if job is None:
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
            raise
