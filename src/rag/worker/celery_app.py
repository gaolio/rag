from __future__ import annotations

from celery import Celery

from rag.utils.config import Config

celery_app = Celery(
    "rag.worker.celery_app",
    broker=Config.REDIS_URL,
    include=["rag.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)
