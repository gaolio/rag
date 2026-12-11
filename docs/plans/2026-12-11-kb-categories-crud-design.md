# Knowledge Base & Categories CRUD Design

**Date:** 2026-12-11  
**Status:** Approved

## Context

Project rebuilt on `src/rag/models` (SQLAlchemy 2.0, integer PKs, no multi-tenant). Old `core`/`api` stack removed. Document upload deferred until KB + category management exists.

## Goals

1. Knowledge base CRUD
2. Category CRUD with two-level tree under a knowledge base
3. Tree-shaped list API for frontend category components
4. Safe delete rules that avoid silent data loss

## Non-Goals

- Document upload / ingest / RAG
- Multi-tenant / API key auth
- Unlimited category depth (only level-1 and level-2)

## Package Layout (domain packages)

```text
src/rag/
  database/                 # existing
  models/                   # existing ORM tables
  knowledge_bases/
    schemas.py
    service.py
    router.py
  categories/
    schemas.py
    service.py
    router.py
  main.py                   # FastAPI app, mount routers
```

Each domain owns its schemas, service, and router. Shared DB session comes from `database/connection.py`.

## Data Model (existing)

- `knowledge_bases`: `id`, `name` (unique), `description`, `is_active`, timestamps
- `knowledge_categories`: `id`, `knowledge_base_id`, `parent_id` (nullable self-FK), `name`, `description`, `sort_order`, `is_active`, timestamps
- `documents.category_id` FK: `ON DELETE SET NULL` at DB level; API still refuses delete when documents reference the category

## Business Rules

### Categories

1. Level-1: `parent_id` must be `NULL`
2. Level-2: `parent_id` points to a level-1 category in the same knowledge base; parent itself must have `parent_id IS NULL` (max depth = 2)
3. Name unique among siblings (`knowledge_base_id` + `parent_id` + `name`)
4. Cannot set `parent_id` to self
5. Cannot set `parent_id` to a descendant (cycle prevention)
6. Child must belong to the same knowledge base as parent; create with `parent_id` validates against parent KB
7. Delete with children → `409`
8. Delete with documents referencing category → `409` (do not rely on silent `SET NULL`)
9. Delete only when no children and no documents

### Knowledge bases

- Delete with any categories or documents → `409`
- Name uniqueness enforced by DB unique constraint; API maps conflict to `409`

## API

Prefix: `/api/v1`

### Knowledge bases

| Method | Path | Notes |
|--------|------|-------|
| POST | `/knowledge-bases` | Create |
| GET | `/knowledge-bases` | List |
| GET | `/knowledge-bases/{id}` | Detail |
| PUT | `/knowledge-bases/{id}` | Update |
| DELETE | `/knowledge-bases/{id}` | 409 if categories/docs exist |

**Body (create/update):** `name` required, `description?`, `is_active?` (default true)  
**Response:** `id`, `name`, `description`, `is_active`, `created_at`, `updated_at`

### Categories

| Method | Path | Notes |
|--------|------|-------|
| POST | `/knowledge-categories` | Create L1/L2 |
| GET | `/knowledge-categories?knowledge_base_id=` | Tree; `knowledge_base_id` required |
| GET | `/knowledge-categories/{id}` | Flat detail |
| PUT | `/knowledge-categories/{id}` | Update fields / reparent with rules |
| DELETE | `/knowledge-categories/{id}` | Per delete rules |

**Create body:** `knowledge_base_id`, `name`, `parent_id?`, `description?`, `sort_order?`, `is_active?`  
**Tree node:** flat fields + `children: CategoryTreeNode[]`  
Sort: `sort_order` asc, then `id` asc

### Errors

- `400` validation / rule violation (bad parent depth, cross-KB parent, self-parent)
- `404` missing resource
- `409` name conflict, has children, has documents, KB not empty

## Testing Strategy

- API tests with FastAPI TestClient + real/test DB session
- Cover: tree shape, sibling name uniqueness, depth limit, delete blockers, KB delete blockers
- Seed demo express-ops category tree can be a later fixture/script (optional for v1)

## Implementation Order

1. App skeleton (`main.py`, session dependency)
2. Knowledge bases domain (CRUD + tests)
3. Categories domain (CRUD + tree + rules + tests)
4. Optional: seed script for express-ops demo categories
