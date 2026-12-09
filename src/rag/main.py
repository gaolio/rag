"""FastAPI 应用入口：挂载路由并初始化数据库。"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from rag.api.documents import documents_router, kb_documents_router
from rag.api.jobs import router as jobs_router
from rag.api.knowledge_bases import router as knowledge_bases_router
from rag.api.rag import router as rag_router
from rag.core.db import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """应用生命周期：启动时初始化数据库表。

    Args:
        _app: FastAPI 应用实例（未使用）。
    """
    init_db()
    yield


app = FastAPI(
    title="RAG API",
    description="API for the RAG model",
    version="0.1.0",
    openapi_url="/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=[
        {
            "name": "RAG",
            "description": "RAG model API",
        }
    ],
    lifespan=lifespan,
)


app.include_router(rag_router)
app.include_router(knowledge_bases_router)
app.include_router(kb_documents_router)
app.include_router(documents_router)
app.include_router(jobs_router)


@app.get("/health")
def health():
    """健康检查接口，返回服务存活状态。"""
    return {"message": "OK"}
