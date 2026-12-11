from datetime import datetime

from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    knowledge_base_id: int
    name: str = Field(min_length=1, max_length=100)
    parent_id: int | None = None
    description: str | None = None
    sort_order: int = 0
    is_active: bool = True


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    parent_id: int | None = None
    description: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class CategoryRead(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    knowledge_base_id: int
    parent_id: int | None
    name: str
    description: str | None
    sort_order: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class CategoryTreeNode(CategoryRead):
    children: list["CategoryTreeNode"] = []
