from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlmodel import Session

from rag.api.deps import get_current_tenant
from rag.core.db import get_session
from rag.core.models.entities import Job, Tenant
from rag.core.schemas.job import JobRead
from rag.core.services import document_service

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobRead)
def get_job(
    job_id: str,
    tenant: Annotated[Tenant, Depends(get_current_tenant)],
    session: Annotated[Session, Depends(get_session)],
) -> Job:
    """按 ID 查询当前租户下的异步任务状态。"""
    return document_service.get_job(
        session,
        tenant_id=tenant.id,
        job_id=job_id,
    )
