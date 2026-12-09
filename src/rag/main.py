from fastapi import FastAPI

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
)


# app.include_router(rag.router)


@app.get("/health")
def health():
    return {"message": "OK"}
