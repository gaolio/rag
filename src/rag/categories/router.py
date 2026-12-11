# rag/categories/router.py
# 知识分类 CRUD 路由

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from rag.categories import service
from rag.categories.schemas import (
    CategoryCreate,
    CategoryRead,
    CategoryTreeNode,
    CategoryUpdate,
)
from rag.deps import get_db

router = APIRouter(
    prefix="/api/v1/knowledge-categories",
    tags=["knowledge-categories"],
)


@router.post("", response_model=CategoryRead, status_code=status.HTTP_201_CREATED)
def create_category(
    body: CategoryCreate,
    db: Annotated[Session, Depends(get_db)],
):
    """创建一级或二级分类。"""
    return service.create_category(db, body)


@router.get("", response_model=list[CategoryTreeNode])
def list_categories(
    db: Annotated[Session, Depends(get_db)],
    knowledge_base_id: Annotated[int, Query(...)],
):
    """按知识库返回分类树；knowledge_base_id 必填。"""
    return service.list_category_tree(db, knowledge_base_id)


@router.get("/{category_id}", response_model=CategoryRead)
def get_category(
    category_id: int,
    db: Annotated[Session, Depends(get_db)],
):
    """获取单个分类详情（扁平）。"""
    return service.get_category(db, category_id)


@router.put("/{category_id}", response_model=CategoryRead)
def update_category(
    category_id: int,
    body: CategoryUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    """更新分类字段或调整父节点。"""
    return service.update_category(db, category_id, body)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: int,
    db: Annotated[Session, Depends(get_db)],
):
    """删除叶子分类（无子分类、无文档引用）。"""
    service.delete_category(db, category_id)
