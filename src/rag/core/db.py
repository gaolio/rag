from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

# Import models so SQLModel.metadata is populated for create_all.
from rag.core.models import entities as _entities  # noqa: F401
from rag.utils.config import Config

_engine: Engine | None = None


def _database_url() -> str:
    """读取 DATABASE_URL（支持测试 monkeypatch 与强制重建）。"""
    return os.getenv("DATABASE_URL", Config.DATABASE_URL)


def get_engine(force_new: bool = False) -> Engine:
    """返回共享 SQLAlchemy Engine，可按需强制重建。"""
    global _engine
    if _engine is not None and not force_new:
        return _engine

    url = _database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    _engine = create_engine(url, connect_args=connect_args)
    return _engine


def init_db(engine: Engine | None = None) -> None:
    """若不存在则创建全部数据库表。"""
    eng = engine or get_engine()
    SQLModel.metadata.create_all(eng)


def get_session() -> Generator[Session, None, None]:
    """产出数据库会话（FastAPI 依赖注入风格）。"""
    with Session(get_engine()) as session:
        yield session
