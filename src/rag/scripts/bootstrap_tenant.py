"""创建租户与一把 API Key，并打印仅一次的原始 Key。"""

from __future__ import annotations

import argparse
import secrets
import sys

from sqlmodel import Session

from rag.core.auth.api_key import hash_api_key, key_prefix
from rag.core.db import get_engine, init_db
from rag.core.models.entities import ApiKey, Tenant


def generate_raw_key() -> str:
    # Prefix helps identify keys in logs; secret is url-safe.
    """生成带 rag_live_ 前缀的一次性原始 API Key。"""
    return f"rag_live_{secrets.token_urlsafe(32)}"


def bootstrap_tenant(name: str = "default", key_name: str = "default") -> str:
    """创建租户与 API Key 记录，返回仅展示一次的原始 Key。"""
    engine = get_engine()
    init_db(engine)

    raw_key = generate_raw_key()
    with Session(engine) as session:
        tenant = Tenant(name=name)
        session.add(tenant)
        session.commit()
        session.refresh(tenant)

        api_key = ApiKey(
            tenant_id=tenant.id,
            name=key_name,
            key_hash=hash_api_key(raw_key),
            prefix=key_prefix(raw_key),
        )
        session.add(api_key)
        session.commit()
        session.refresh(api_key)

        print(f"tenant_id={tenant.id}")
        print(f"tenant_name={tenant.name}")
        print(f"api_key_id={api_key.id}")
        print(f"api_key_prefix={api_key.prefix}")
        print(f"api_key={raw_key}")
        print("Store the api_key now; it will not be shown again.", file=sys.stderr)

    return raw_key


def main(argv: list[str] | None = None) -> None:
    """命令行入口：解析参数并引导创建租户。"""
    parser = argparse.ArgumentParser(description="Bootstrap a tenant + API key")
    parser.add_argument(
        "name",
        nargs="?",
        default="default",
        help="Tenant name (default: default)",
    )
    parser.add_argument(
        "--key-name",
        default="default",
        help="API key display name (default: default)",
    )
    args = parser.parse_args(argv)
    bootstrap_tenant(name=args.name, key_name=args.key_name)


if __name__ == "__main__":
    main()
