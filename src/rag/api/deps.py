from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session

from rag.core.auth.api_key import resolve_tenant
from rag.core.db import get_session
from rag.core.models.entities import Tenant

_bearer = HTTPBearer(auto_error=False)


def get_current_tenant(
    session: Annotated[Session, Depends(get_session)],
    credentials: Annotated[
        Optional[HTTPAuthorizationCredentials], Depends(_bearer)
    ],
) -> Tenant:
    """Resolve tenant from `Authorization: Bearer <api_key>` or raise 401."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
            headers={"WWW-Authenticate": "Bearer"},
        )

    tenant = resolve_tenant(session, credentials.credentials)
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return tenant
