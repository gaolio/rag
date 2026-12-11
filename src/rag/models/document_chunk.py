from datetime import datetime

from sqlalchemy import (
    String,
    Text,
    Integer,
    BigInteger,
    DateTime,
    ForeignKey,
    JSON,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from rag.database.base import Base


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    __table_args__ = (
        UniqueConstraint(
            "version_id",
            "chunk_index",
            name="uq_version_chunk_index",
        ),
    )

    # Chunk ID
    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    # 所属文档
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # 所属文档版本
    version_id: Mapped[int] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Chunk 在文档中的顺序
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # Chunk 文本内容
    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    # Chunk 内容哈希
    content_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    # 所属章节
    section_title: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )

    # Token 数量
    token_count: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # 其他元数据
    # 例如 Header 1、Header 2、适用岗位等
    metadata_: Mapped[dict] = mapped_column(
        "metadata",
        JSON,
        default=dict,
        nullable=False,
    )

    # Qdrant Point ID
    qdrant_point_id: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )

    # 创建时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
