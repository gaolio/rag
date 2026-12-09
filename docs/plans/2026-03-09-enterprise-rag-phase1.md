# Enterprise RAG Phase 1 Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 把现有 PoC 升级为一期可试用平台：SQLite 元数据、API Key→tenant→KB、文档上传/覆盖/删除、Celery 异步入库、Ask（hybrid+rerank+LLM+citation）、Langfuse SaaS。

**Architecture:** 单包 `rag`；FastAPI 与 Celery worker 共用 `core`/`store`；Qdrant 统一 collection + payload 强制过滤；LLM Provider 默认 Ollama。

**Tech Stack:** FastAPI, SQLModel/SQLite, Celery, Redis, Qdrant, FlagEmbedding (BGE-M3 + reranker), Ollama, Langfuse, pytest

**Design ref:** `docs/plans/2026-03-09-enterprise-rag-phase1-design.md`

---

### Task 1: Dependencies and config skeleton

**Files:**
- Modify: `pyproject.toml`
- Modify: `src/rag/utils/config.py`
- Create: `.env.example`

**Step 1: Add dependencies**

Add to `pyproject.toml` dependencies (keep existing ones; remove or stop using chromadb path later):

- `sqlmodel>=0.0.22`
- `celery[redis]>=5.4.0`
- `redis>=5.0.0`
- `langfuse>=2.0.0` (或当前稳定大版本)
- `pypdf` 已存在

**Step 2: Extend Config**

In `src/rag/utils/config.py` add env-backed settings:

- `DATABASE_URL` default `sqlite:///./data/app.db`
- `REDIS_URL` default `redis://localhost:6379/0`
- `QDRANT_URL` default `http://localhost:6333`
- `QDRANT_COLLECTION` default `rag_chunks`
- `UPLOAD_DIR` default `data/uploads`
- `LLM_PROVIDER` default `ollama`
- `OLLAMA_BASE_URL`, `OLLAMA_MODEL`
- `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`
- `API_KEY_HASH_PEPPER` (optional)

Remove reliance on Chroma path in new code; leave old `VECTOR_STORE_PATH` unused or document deprecated.

**Step 3: Write `.env.example`** with the keys above (no secrets).

**Step 4: Commit**

```bash
git add pyproject.toml src/rag/utils/config.py .env.example
git commit -m "chore: add phase1 deps and config skeleton"
```

---

### Task 2: SQLite models and DB session

**Files:**
- Create: `src/rag/core/db.py`
- Create: `src/rag/core/models/__init__.py`
- Create: `src/rag/core/models/entities.py`
- Create: `tests/core/test_models.py`

**Step 1: Write failing test**

```python
# tests/core/test_models.py
from sqlmodel import Session, select
from rag.core.db import init_db, get_engine
from rag.core.models.entities import Tenant, KnowledgeBase

def test_create_tenant_and_kb(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    engine = get_engine(force_new=True)
    init_db(engine)
    with Session(engine) as session:
        t = Tenant(name="acme")
        session.add(t)
        session.commit()
        session.refresh(t)
        kb = KnowledgeBase(tenant_id=t.id, name="default")
        session.add(kb)
        session.commit()
        assert session.exec(select(KnowledgeBase)).first().name == "default"
```

**Step 2: Run test — expect FAIL** (modules missing)

```bash
pytest tests/core/test_models.py::test_create_tenant_and_kb -v
```

**Step 3: Implement entities**

Tables: `Tenant`, `ApiKey`, `KnowledgeBase`, `Document`, `Job` per design doc (UUID str ids, enums as str fields).

**Step 4: Implement `db.py`**

`get_engine()`, `init_db()`, `get_session()` generator.

**Step 5: Run test — expect PASS**

**Step 6: Commit**

```bash
git add src/rag/core tests/core/test_models.py
git commit -m "feat: add sqlite entities and db session"
```

---

### Task 3: API Key auth (tenant binding)

**Files:**
- Create: `src/rag/core/auth/api_key.py`
- Create: `src/rag/api/deps.py`
- Create: `tests/core/test_api_key_auth.py`
- Create: `src/rag/scripts/bootstrap_tenant.py` (or `python -m rag.bootstrap`)

**Step 1: Failing tests**

- `hash_api_key` / `verify` roundtrip
- `resolve_tenant(session, raw_key)` returns tenant or None
- Invalid key → None

**Step 2: Implement** SHA256(`pepper + key`) store hash; store `prefix` (first 8 chars) for display.

**Step 3: Bootstrap script** creates tenant + prints one-time raw key.

**Step 4: `deps.get_current_tenant`** FastAPI dependency: parse Bearer, 401 if missing/invalid.

**Step 5: Commit**

```bash
git commit -m "feat: api key auth bound to tenant"
```

---

### Task 4: Knowledge base CRUD API

**Files:**
- Create: `src/rag/core/schemas/kb.py`
- Create: `src/rag/api/knowledge_bases.py`
- Modify: `src/rag/main.py` — include router, `init_db` on startup
- Create: `tests/api/test_knowledge_bases.py` (httpx AsyncClient / TestClient)

**Step 1: Test** create + list KB scoped to tenant; other tenant key cannot see it.

**Step 2: Implement** `POST/GET /api/v1/knowledge-bases`.

**Step 3: Commit**

```bash
git commit -m "feat: knowledge base create and list API"
```

---

### Task 5: Upload storage + document records (sync path without Celery yet)

**Files:**
- Create: `src/rag/core/services/document_service.py`
- Create: `src/rag/api/documents.py`
- Create: `tests/api/test_documents_upload.py`

**Step 1: Test** multipart upload MD → file under `UPLOAD_DIR/{tenant}/{kb}/{doc_id}/`, document row `pending`, job row `pending` (celery_task_id null ok).

**Step 2: Implement** save file, checksum, create Document+Job; validate kb belongs to tenant; only `.md`/`.pdf`.

**Step 3: GET document by id (tenant scoped).**

**Step 4: Commit**

```bash
git commit -m "feat: document upload and metadata records"
```

---

### Task 6: Celery app + ingest task wiring

**Files:**
- Create: `src/rag/worker/celery_app.py`
- Create: `src/rag/worker/tasks.py`
- Modify: `document_service` to `.delay(job_id)` after create
- Create: `tests/worker/test_ingest_task_status.py` (eager mode)

**Step 1: Config Celery** `broker=REDIS_URL`, `task_always_eager` in tests via fixture.

**Step 2: Stub task** `ingest_document(job_id)` sets job running→succeeded and document ready (fake parse) — prove status machine.

**Step 3: Test** upload triggers eager task → document `ready`.

**Step 4: Commit**

```bash
git commit -m "feat: celery ingest task status machine"
```

---

### Task 7: Real parse/split for MD + PDF in ingest

**Files:**
- Modify: `src/rag/chunk/markdown.py` (reuse)
- Create: `src/rag/chunk/pdf.py`
- Create: `src/rag/core/services/ingest_service.py`
- Modify: `src/rag/worker/tasks.py`
- Test: `tests/worker/test_ingest_parse.py`

**Step 1: Test** MD file → N chunks with metadata; PDF fixture → text chunks.

**Step 2: Implement** parse by content_type; stages update job `progress`/`stage`.

**Step 3: Commit**

```bash
git commit -m "feat: ingest parse and split md/pdf"
```

---

### Task 8: Vector store lifecycle (filters, new point ids, purge)

**Files:**
- Modify: `src/rag/store/vector_store.py`
- Create: `tests/store/test_vector_payload.py` (unit for id/payload; integration optional mark)

**Step 1: Change Point ID** to uuid5 of `f"{document_id}:{chunk_index}:{version}"`.

**Step 2: Payload** always include `tenant_id`, `kb_id`, `document_id`, `version`, `chunk_id`, `chunk_index`.

**Step 3: `hybrid_search`** require `tenant_id`+`kb_id` Filter; refuse unfiltered search.

**Step 4: `delete_document_points` / `purge_old_versions`.**

**Step 5: Wire ingest_service** embed+upsert+purge; use Config QDRANT_URL/COLLECTION.

**Step 6: Commit**

```bash
git commit -m "feat: qdrant lifecycle ids filters and purge"
```

---

### Task 9: Reupload + delete APIs

**Files:**
- Modify: `src/rag/api/documents.py`
- Modify: `src/rag/worker/tasks.py` — `delete_document` task
- Test: `tests/api/test_document_lifecycle.py`

**Step 1: Reupload** bumps version, 409 if `indexing`, enqueues ingest.

**Step 2: DELETE** soft-delete + delete task removes points.

**Step 3: GET job** endpoint `GET /api/v1/jobs/{job_id}`.

**Step 4: Commit**

```bash
git commit -m "feat: document reupload delete and job status API"
```

---

### Task 10: LLM Provider + Ask service

**Files:**
- Create: `src/rag/core/llm/base.py`
- Create: `src/rag/core/llm/ollama.py`
- Create: `src/rag/core/llm/openai_compatible.py`
- Create: `src/rag/core/llm/factory.py`
- Create: `src/rag/core/services/ask_service.py`
- Create: `src/rag/core/schemas/rag.py`
- Rewrite: `src/rag/api/rag.py` (remove `rag_project_test` imports)
- Modify: `src/rag/main.py` include ask router
- Test: `tests/core/test_ask_service.py` (mock retrieve + mock LLM)

**Step 1: Test** ask_service with mocks returns answer + sources with citation_id.

**Step 2: Implement** prompt with `[n]` + simple token budget trim.

**Step 3: API** `POST /api/v1/rag/ask` with tenant/kb checks.

**Step 4: Commit**

```bash
git commit -m "feat: ask API with llm provider and citations"
```

---

### Task 11: Langfuse observability

**Files:**
- Create: `src/rag/core/obs/langfuse.py`
- Modify: `ask_service.py` — spans retrieve/rerank/generate
- Optional: ingest task span
- Test: `tests/core/test_obs_langfuse.py` (mock client; ensure no throw when disabled)

**Step 1: If keys missing, no-op tracer.**

**Step 2: If keys present, create trace + spans + usage.**

**Step 3: Commit**

```bash
git commit -m "feat: langfuse saas tracing for ask pipeline"
```

---

### Task 12: Cleanup, docker-compose, README

**Files:**
- Create: `docker-compose.yml` — `qdrant`, `redis`
- Modify: `README.md` — run API, worker, bootstrap, upload, ask
- Delete or gut dead Chroma-only paths if safe; empty `service/embeding.py` remove or implement unused delete
- Fix any leftover broken imports

**Step 1: Document** ports, env, celery command, bootstrap.

**Step 2: Manual smoke checklist** in README.

**Step 3: Commit**

```bash
git commit -m "docs: phase1 runbook and compose for qdrant redis"
```

---

### Task 13: Verification gate

**Step 1: Run**

```bash
pytest -q
ruff check src tests
```

**Step 2: Manual** (if services up): bootstrap → create KB → upload MD → poll job → ask → confirm Langfuse/trace logs.

**Step 3: Confirm** phase1 scope; note phase2 backlog in design doc already.

---

## Execution notes

- Prefer TDD order within each task.
- Keep commits per task unless user asks to batch.
- Do not force-push; do not amend others' commits.
- SQLite path must be shared absolute path for API + worker processes.
