from fastapi import FastAPI

from rag.knowledge_bases.router import router as kb_router

app = FastAPI(title="RAG API", version="0.1.0")
app.include_router(kb_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
