# rag/main.py
# FastAPI 应用入口

from fastapi import FastAPI

from rag.categories.router import router as category_router
from rag.knowledge_bases.router import router as kb_router

app = FastAPI(title="RAG API", version="0.1.0")

# 挂载知识库与分类路由
app.include_router(kb_router)
app.include_router(category_router)


@app.get("/health")
def health() -> dict[str, str]:
    """健康检查。"""
    return {"status": "ok"}
