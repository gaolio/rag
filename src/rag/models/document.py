from datetime import datetime

from sqlalchemy import (
    String,
    Text,
    BigInteger,
    Integer,
    Boolean,
    DateTime,
    ForeignKey,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from rag.database.base import Base


class Document(Base):
    __tablename__ = "documents"

    # 文档 ID
    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )

    # 所属知识库
    knowledge_base_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # 所属分类
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("knowledge_categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # 文档名称
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # 原始文件名
    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # 文件扩展名
    file_extension: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    # MIME 类型
    mime_type: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    # 文件大小（字节）
    file_size: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False,
    )

    # SHA256 文件哈希
    file_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )

    # 原始文件存储位置
    storage_key: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )

    # 业务文档类型
    document_type: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    # 适用岗位，第一版先用逗号分隔的字符串
    # 例如：courier,warehouse_staff
    applicable_roles: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # 当前版本号
    current_version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )

    # 文档处理状态
    # pending / processing / completed / failed
    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
        index=True,
    )

    # 处理失败原因
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    # 是否启用
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    # 创建时间
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # 更新时间
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
