# Enterprise RAG (Phase 1)

Multi-tenant RAG API: knowledge bases, async document ingest (Celery + Redis), Qdrant retrieval, and ask with citations.

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/)
- Docker (for Qdrant + Redis)
- An LLM endpoint (Ollama by default, or OpenAI-compatible)

## Quick start

### 1. Infrastructure

```bash
docker compose up -d
```

Starts **Qdrant** (`localhost:6333`) and **Redis** (`localhost:6379`).

### 2. Install dependencies

```bash
cp .env.example .env   # edit as needed
uv sync
```

### 3. Bootstrap a tenant + API key

```bash
uv run python -m rag.scripts.bootstrap_tenant
```

Prints `tenant_id` and a one-time `api_key` (e.g. `rag_live_...`). Store the key; it is not shown again.

All API calls below use:

```text
Authorization: Bearer <api_key>
```

### 4. Run the API

```bash
uv run uvicorn rag.main:app --reload
```

- Health: `GET http://localhost:8000/health`
- OpenAPI: http://localhost:8000/docs

### 5. Run the Celery worker

In a second terminal (required for document ingest):

```bash
uv run celery -A rag.worker.celery_app worker -l info
```

## Example API flow

Replace `$API_KEY` and IDs from responses.

### Create a knowledge base

```bash
curl -s -X POST http://localhost:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name":"demo","description":"phase1 kb"}'
```

### Upload a document

```bash
curl -s -X POST "http://localhost:8000/api/v1/knowledge-bases/$KB_ID/documents" \
  -H "Authorization: Bearer $API_KEY" \
  -F "file=@./data/knowledge/error-service.md"
```

Poll document status until ingest finishes (`ready` / `failed`):

```bash
curl -s "http://localhost:8000/api/v1/documents/$DOC_ID" \
  -H "Authorization: Bearer $API_KEY"
```

If you know a job id, you can also check:

```bash
curl -s "http://localhost:8000/api/v1/jobs/$JOB_ID" \
  -H "Authorization: Bearer $API_KEY"
```

### Ask

```bash
curl -s -X POST http://localhost:8000/api/v1/rag/ask \
  -H "Authorization: Bearer $API_KEY" \
  -H "Content-Type: application/json" \
  -d "{\"kb_id\":\"$KB_ID\",\"question\":\"服务报错怎么排查？\",\"top_k\":5}"
```

## Configuration

See `.env.example`. Important variables:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLite (default) or other SQLAlchemy URL |
| `REDIS_URL` | Celery broker/backend |
| `QDRANT_URL` / `QDRANT_COLLECTION` | Vector store |
| `LLM_PROVIDER` | `ollama` (default) or `openai` |
| `OLLAMA_*` | Local Ollama endpoint/model |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_MODEL` | OpenAI-compatible LLM |
| `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` / `LANGFUSE_HOST` | Optional tracing (empty = disabled) |

### Langfuse (optional)

Leave `LANGFUSE_*` empty to disable. To enable SaaS tracing, set public/secret keys and optionally `LANGFUSE_HOST` (defaults to `https://cloud.langfuse.com`).

## Notes

- **Auth**: Bearer API key from bootstrap; keys are hashed at rest.
- **Vector store**: Phase 1 uses **Qdrant**. Chroma (`chromadb` / `langchain-chroma` in `pyproject.toml`, `VECTOR_STORE_PATH` / `COLLECTION_NAME`) is **deprecated** leftover from the PoC and should not be used for new work.
- Design docs: `docs/plans/` and `docs/企业级能力-现状分析与疑问说明.md`.
