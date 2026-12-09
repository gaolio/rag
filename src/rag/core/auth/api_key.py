from __future__ import annotations

import hashlib
import hmac
import os
from typing import Optional

from sqlmodel import Session, select

from rag.core.models.entities import ApiKey, Tenant
from rag.utils.config import Config


def _pepper() -> str:
    """Read pepper at call time so tests can monkeypatch env."""
    return os.getenv("API_KEY_HASH_PEPPER", Config.API_KEY_HASH_PEPPER)


def hash_api_key(raw_key: str) -> str:
    """Return SHA256 hex digest of pepper + raw key."""
    material = f"{_pepper()}{raw_key}".encode("utf-8")
    return hashlib.sha256(material).hexdigest()


def verify_api_key(raw_key: str, key_hash: str) -> bool:
    """Constant-time compare of hash_api_key(raw_key) against stored hash."""
    return hmac.compare_digest(hash_api_key(raw_key), key_hash)


def key_prefix(raw_key: str, length: int = 8) -> str:
    """First N characters of the raw key for display."""
    return raw_key[:length]


def resolve_tenant(session: Session, raw_key: str) -> Optional[Tenant]:
    """Look up active tenant by raw API key; return None if invalid."""
    if not raw_key:
        return None

    digest = hash_api_key(raw_key)
    api_key = session.exec(
        select(ApiKey).where(
            ApiKey.key_hash == digest,
            ApiKey.status == "active",
        )
    ).first()
    if api_key is None:
        return None

    tenant = session.get(Tenant, api_key.tenant_id)
    if tenant is None or tenant.status != "active":
        return None
    return tenant
