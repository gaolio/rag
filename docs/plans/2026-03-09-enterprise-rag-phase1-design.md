# Enterprise RAG Phase 1 Design

> 日期：2026-03-09  
> 状态：已批准（方案 1 + §1/§2/§3）  
> 相关：`docs/企业级能力-现状分析与疑问说明.md`

## Goal

将对内 PoC（Markdown 切分 + Qdrant 混合检索 + Rerank）升级为可试用的一期企业 RAG 平台：**文档生命周期、Celery 异步任务、完整 Ask（citation）、API Key→tenant→KB 隔离、Langfuse SaaS Trace**。

## Decisions (locked)

| 项 | 选择 |
|----|------|
| 产品 | 对内企业平台，7 项能力分期 |
| 一期范围 | 生命周期 + 异步 + Ask + API Key + Langfuse |
| 文档源 | 上传 Markdown / PDF，本地磁盘 |
| 版本 | 覆盖最新；`version` 字段预留，二期回滚 |
| 元数据 | SQLite |
| 任务 | Redis + Celery |
| 向量 | Qdrant 唯一；去掉 Chroma |
| 向量隔离 | 统一 collection + payload 强制 `tenant_id`/`kb_id` filter |
| LLM | Provider 抽象，默认 Ollama，可切 openai_compatible |
| 可观测 | Langfuse SaaS；不可用时降级日志 |
| 架构 | 单包 `rag`：API 与 Worker 共用 core |
| 一期不做 | JWT/RBAC UI、Rewrite/MultiQuery/Parent-Child、Compression、完整评测、每 KB 独立 collection、版本回滚 UI |

## Architecture

```
Client
  │  Bearer API Key
  ▼
FastAPI (rag.main)
  ├─ auth: api_key → tenant
  ├─ KB / Document / Job APIs
  └─ POST /api/v1/rag/ask
        │
        ├─ retrieve (Qdrant hybrid + filter) → rerank
        ├─ LLM Provider (Ollama default)
        └─ Langfuse spans
  │
  ▼ enqueue
Celery Worker (rag.worker)
  ├─ ingest: parse → split → embed → upsert → purge old version
  └─ delete: remove points by document_id
  │
  ▼
SQLite (meta)  │  Qdrant (vectors)  │  data/uploads (files)
```

## Package layout

```
src/rag/
  main.py                 # FastAPI app, mount routers
  api/
    deps.py               # get_db, get_tenant
    knowledge_bases.py
    documents.py
    jobs.py
    rag.py                # ask
  core/
    db.py                 # engine, session, init
    models/               # SQLModel/SQLAlchemy tables
    schemas/              # Pydantic API schemas
    services/
      document_service.py
      ingest_service.py
      ask_service.py
    auth/api_key.py
    llm/base.py, ollama.py, openai_compatible.py
    obs/langfuse.py
  chunk/                  # existing markdown (+ pdf parser)
  retrieval/reranker.py   # existing
  store/vector_store.py   # extend: filters, lifecycle ids
  worker/
    celery_app.py
    tasks.py
  utils/config.py         # extended env
data/
  app.db
  uploads/{tenant_id}/{kb_id}/{document_id}/...
```

## Data model

### SQLite tables

- **tenants**: `id`, `name`, `status`, `created_at`
- **api_keys**: `id`, `tenant_id`, `name`, `key_hash`, `prefix`, `status`, `created_at`
- **knowledge_bases**: `id`, `tenant_id`, `name`, `description`, `status`, `created_at`
- **documents**: `id`, `tenant_id`, `kb_id`, `title`, `source_type` (`upload`), `storage_path`, `content_type`, `checksum`, `version` (int, default 1), `status` (`pending|indexing|ready|failed|deleted`), `error_message`, `created_at`, `updated_at`
- **jobs**: `id`, `tenant_id`, `type` (`ingest|reindex|delete`), `document_id`, `status` (`pending|running|succeeded|failed`), `progress` (0–100), `stage`, `attempts`, `celery_task_id`, `error`, `created_at`, `updated_at`

Bootstrap：CLI/脚本创建 tenant + 明文 API Key（只展示一次）+ 可选默认 KB。

### Qdrant payload

统一 collection（如 `rag_chunks`）：

- `tenant_id`, `kb_id`, `document_id`, `version`, `chunk_id`, `chunk_index`
- `page_content`, `metadata`（含 headers 等）, `content_hash`
- Point ID：由 `(document_id, chunk_index, version)` 稳定派生（uuid5）
- 所有 query **必须** filter `tenant_id` + `kb_id`

更新：新 version upsert 成功后删除同 `document_id` 且 `version < current` 的 points。

## API

| Method | Path | Notes |
|--------|------|-------|
| POST | `/api/v1/knowledge-bases` | 创建 KB |
| GET | `/api/v1/knowledge-bases` | 本 tenant |
| POST | `/api/v1/knowledge-bases/{kb_id}/documents` | multipart upload |
| GET | `/api/v1/documents/{doc_id}` | 状态 |
| POST | `/api/v1/documents/{doc_id}/reupload` | version+1 + ingest |
| DELETE | `/api/v1/documents/{doc_id}` | soft delete + delete job |
| GET | `/api/v1/jobs/{job_id}` | 进度 |
| POST | `/api/v1/rag/ask` | `{kb_id, question, top_k}` |
| GET | `/health` | 存活 |

错误：`400/401/403/404/409/500` + `request_id`。Indexing 中重复上传 → `409`。

## Job flows

**Ingest:** parse → split → embed → upsert → purge old versions → `documents.status=ready`  
失败：解析类不重试；网络类指数退避，写 `jobs.error`。

**Delete:** filter delete points → 可选删文件 → 保持 `deleted`。

## Ask pipeline

1. Auth + KB 属于 tenant  
2. Langfuse trace  
3. Hybrid retrieve（现有 dense+sparse+RRF）+ payload filter  
4. Rerank  
5. 简单 token 预算裁剪  
6. LLM generate + `[n]` citation  
7. 返回 `answer` + `sources`；usage 写入 Langfuse  

一期不做 Rewrite / Multi Query / Parent-Child / Compression。

## Observability

- Langfuse cloud keys via env  
- Spans: `retrieve`, `rerank`, `generate`  
- Optional ingest job traces  
- Langfuse down → structured logs only, never block request  

## Config (env)

`DATABASE_URL`, `REDIS_URL`, `QDRANT_URL`, `QDRANT_COLLECTION`, `UPLOAD_DIR`, `LLM_PROVIDER`, `OLLAMA_*` / `OPENAI_*`, `LANGFUSE_*`, `API`/`CELERY` 相关，保留现有 `CHUNK_*`。

## Phase 2+ (out of scope here)

JWT/RBAC、高级检索、上下文压缩、评测（Recall/MRR/NDCG/Faithfulness）、强隔离 collection、版本回滚、外部文档源同步。

## Risks

- SQLite + 多 Celery worker：写入用短事务；必要时单 writer 或二期迁 Postgres  
- BGE 模型加载重：worker 内全局单例；API 与 worker 进程分离  
- 旧 content-hash Point ID 与新 ID 策略不兼容：一期可新 collection 名或迁移说明  
