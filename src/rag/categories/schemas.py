# rag/categories/schemas.py
# 知识分类请求 / 响应模型

from datetime import datetime

from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    """创建分类（一级或二级）。"""

    # 所属知识库 ID
    knowledge_base_id: int
    # 分类名称
    name: str = Field(min_length=1, max_length=100)
    # 父分类 ID；为空表示一级分类
    parent_id: int | None = None
    # 描述
    description: str | None = None
    # 排序值，越小越靠前
    sort_order: int = 0
    # 是否启用
    is_active: bool = True


class CategoryUpdate(BaseModel):
    """更新分类（仅提交需要修改的字段）。"""

    # 分类名称
    name: str | None = Field(default=None, min_length=1, max_length=100)
    # 父分类 ID；可改为其他一级分类，或置空升为一级
    parent_id: int | None = None
    # 描述
    description: str | None = None
    # 排序值
    sort_order: int | None = None
    # 是否启用
    is_active: bool | None = None


class CategoryRead(BaseModel):
    """分类详情（扁平结构）。"""

    model_config = {"from_attributes": True}

    # 主键
    id: int
    # 所属知识库 ID
    knowledge_base_id: int
    # 父分类 ID
    parent_id: int | None
    # 分类名称
    name: str
    # 描述
    description: str | None
    # 排序值
    sort_order: int
    # 是否启用
    is_active: bool
    # 创建时间
    created_at: datetime
    # 更新时间
    updated_at: datetime


class CategoryTreeNode(CategoryRead):
    """树节点：在扁平字段基础上增加 children。"""

    # 子分类列表
    children: list["CategoryTreeNode"] = []
