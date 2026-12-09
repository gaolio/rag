from __future__ import annotations

import os
from collections.abc import Generator
from typing import Optional

from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine

# Import models so SQLModel.metadata is populated for create_all.
from rag.core.models import entities as _entities  # noqa: F401
from rag.utils.config import Config

_engine: Optional[Engine] = None


def _database_url() -> str:
    """Read DATABASE_URL fresh (supports test monkeypatch + force_new)."""
    return os.getenv("DATABASE_URL", Config.DATABASE_URL)


def get_engine(force_new: bool = False) -> Engine:
    """Return a shared SQLAlchemy engine, optionally recreating it."""
    global _engine
    if _engine is not None and not force_new:
        return _engine

    url = _database_url()
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    _engine = create_engine(url, connect_args=connect_args)
    return _engine


def init_db(engine: Optional[Engine] = None) -> None:
    """Create all tables if they do not exist."""
    eng = engine or get_engine()
    SQLModel.metadata.create_all(eng)


def get_session() -> Generator[Session, None, None]:
    """Yield a DB session (FastAPI dependency style)."""
    with Session(get_engine()) as session:
        yield session
