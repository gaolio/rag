from datetime import datetime

from sqlalchemy import (
    String,
    BigInteger,
    Integer,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from rag.database.base import Base


class DocumentVersion(Base):
    __tablename__ = "document_versions"

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "version_number",
            name="uq_document_version_number",
        ),
    )

    # 版本记录 ID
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

    # 版本号
    version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    # 原始文件名
    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # 文件哈希
    file_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    # 原始文件存储位置
    storage_key: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    # 解析后的 Markdown 文件存储位置
    markdown_storage_key: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    # 文件大小
    file_size: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    # 版本处理状态
    # pending / processing / completed / failed
    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    # 创建时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
