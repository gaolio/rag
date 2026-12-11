# rag/knowledge_bases/schemas.py
# 知识库请求 / 响应模型

from datetime import datetime

from pydantic import BaseModel, Field


class KnowledgeBaseCreate(BaseModel):
    """创建知识库。"""

    # 知识库名称
    name: str = Field(min_length=1, max_length=100)
    # 描述
    description: str | None = None
    # 是否启用
    is_active: bool = True


class KnowledgeBaseUpdate(BaseModel):
    """更新知识库（仅提交需要修改的字段）。"""

    # 知识库名称
    name: str | None = Field(default=None, min_length=1, max_length=100)
    # 描述
    description: str | None = None
    # 是否启用
    is_active: bool | None = None


class KnowledgeBaseRead(BaseModel):
    """知识库详情响应。"""

    model_config = {"from_attributes": True}

    # 主键
    id: int
    # 知识库名称
    name: str
    # 描述
    description: str | None
    # 是否启用
    is_active: bool
    # 创建时间
    created_at: datetime
    # 更新时间
    updated_at: datetime
