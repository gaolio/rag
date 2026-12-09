from __future__ import annotations

import hashlib
import hmac
import os

from sqlmodel import Session, select

from rag.core.models.entities import ApiKey, Tenant
from rag.utils.config import Config


def _pepper() -> str:
    """运行时读取 API Key 哈希 pepper，便于测试 monkeypatch。"""
    return os.getenv("API_KEY_HASH_PEPPER", Config.API_KEY_HASH_PEPPER)


def hash_api_key(raw_key: str) -> str:
    """计算 pepper + 原始 Key 的 SHA256 十六进制摘要。"""
    material = f"{_pepper()}{raw_key}".encode()
    return hashlib.sha256(material).hexdigest()


def verify_api_key(raw_key: str, key_hash: str) -> bool:
    """常量时间比较原始 Key 哈希与库中存储值。"""
    return hmac.compare_digest(hash_api_key(raw_key), key_hash)


def key_prefix(raw_key: str, length: int = 8) -> str:
    """截取原始 Key 前 N 位，用于展示前缀。"""
    return raw_key[:length]


def resolve_tenant(session: Session, raw_key: str) -> Tenant | None:
    """根据原始 API Key 查找活跃租户；无效则返回 None。"""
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
