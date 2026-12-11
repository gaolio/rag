# rag/deps.py
# FastAPI 依赖注入

from collections.abc import Generator

from sqlalchemy.orm import Session

from rag.database.connection import SessionLocal


def get_db() -> Generator[Session, None, None]:
    """获取数据库会话；请求结束时自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
