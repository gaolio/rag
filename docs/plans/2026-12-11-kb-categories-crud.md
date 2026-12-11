# Knowledge Base & Categories CRUD Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Rebuild FastAPI domain packages for knowledge-base and category CRUD (tree list, safe deletes) on top of existing `src/rag/models`.

**Architecture:** Domain packages (`knowledge_bases/`, `categories/`) each own schemas, service, and router. Shared SQLAlchemy session from `database/connection.py`. No tenant/auth. Max category depth = 2.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 ORM, Pydantic v2, pytest + httpx TestClient, PostgreSQL via `DATABASE_URL`.

**Design doc:** `docs/plans/2026-12-11-kb-categories-crud-design.md`

---

### Task 1: App skeleton + session dependency

**Files:**
- Create: `src/rag/deps.py`
- Create: `src/rag/main.py`
- Modify: `src/rag/database/connection.py` (add `get_db` generator if missing)
- Test: `tests/test_health.py`

**Step 1: Add session dependency**

In `src/rag/deps.py`:

```python
from collections.abc import Generator

from sqlalchemy.orm import Session

from rag.database.connection import SessionLocal


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

**Step 2: Create FastAPI app**

In `src/rag/main.py`:

```python
from fastapi import FastAPI

app = FastAPI(title="RAG API", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
```

(Routers will be included in later tasks.)

**Step 3: Write failing/passing health test**

```python
# tests/test_health.py
from fastapi.testclient import TestClient

from rag.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}
```

**Step 4: Run test**

Run: `uv run pytest tests/test_health.py -v`  
Expected: PASS

**Step 5: Commit**

```bash
git add src/rag/deps.py src/rag/main.py tests/test_health.py
git commit -m "feat: add FastAPI app skeleton and DB session dependency"
```

---

### Task 2: Knowledge base schemas + service create/list

**Files:**
- Create: `src/rag/knowledge_bases/__init__.py`
- Create: `src/rag/knowledge_bases/schemas.py`
- Create: `src/rag/knowledge_bases/service.py`
- Create: `tests/knowledge_bases/test_service.py` (or API tests in Task 3)
- Test: `tests/knowledge_bases/conftest.py` (shared DB fixture)

**Step 1: Schemas**

```python
# src/rag/knowledge_bases/schemas.py
from datetime import datetime

from pydantic import BaseModel, Field


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    is_active: bool = True


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    is_active: bool | None = None


class KnowledgeBaseRead(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    name: str
    description: str | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
```

**Step 2: Service create + list**

```python
# src/rag/knowledge_bases/service.py
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from rag.models.knowledge_base import KnowledgeBase
from rag.knowledge_bases.schemas import KnowledgeBaseCreate, KnowledgeBaseUpdate


def create_knowledge_base(db: Session, data: KnowledgeBaseCreate) -> KnowledgeBase:
    kb = KnowledgeBase(
        name=data.name,
        description=data.description,
        is_active=data.is_active,
    )
    db.add(kb)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Knowledge base name already exists",
        )
    db.refresh(kb)
    return kb


def list_knowledge_bases(db: Session) -> list[KnowledgeBase]:
    stmt = select(KnowledgeBase).order_by(KnowledgeBase.id)
    return list(db.scalars(stmt).all())
```

**Step 3: Test create + list via service (use real SessionLocal or transactional fixture)**

Prefer API-level tests in Task 3 if fixture setup is shared. Minimal service test optional.

**Step 4: Commit schemas + service create/list**

```bash
git add src/rag/knowledge_bases/
git commit -m "feat: knowledge base schemas and create/list service"
```

---

### Task 3: Knowledge base get/update/delete + router + API tests

**Files:**
- Create: `src/rag/knowledge_bases/router.py`
- Modify: `src/rag/knowledge_bases/service.py`
- Modify: `src/rag/main.py` (include router)
- Create: `tests/knowledge_bases/conftest.py`
- Create: `tests/knowledge_bases/test_api.py`

**Step 1: Extend service**

```python
def get_knowledge_base(db: Session, kb_id: int) -> KnowledgeBase:
    kb = db.get(KnowledgeBase, kb_id)
    if kb is None:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return kb


def update_knowledge_base(
    db: Session, kb_id: int, data: KnowledgeBaseUpdate
) -> KnowledgeBase:
    kb = get_knowledge_base(db, kb_id)
    payload = data.model_dump(exclude_unset=True)
    for key, value in payload.items():
        setattr(kb, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Knowledge base name already exists",
        )
    db.refresh(kb)
    return kb


def delete_knowledge_base(db: Session, kb_id: int) -> None:
    from rag.models.knowledge_category import KnowledgeCategory
    from rag.models.document import Document

    kb = get_knowledge_base(db, kb_id)
    has_categories = db.scalar(
        select(KnowledgeCategory.id)
        .where(KnowledgeCategory.knowledge_base_id == kb_id)
        .limit(1)
    )
    if has_categories is not None:
        raise HTTPException(
            status_code=409,
            detail="Knowledge base has categories; delete them first",
        )
    has_docs = db.scalar(
        select(Document.id).where(Document.knowledge_base_id == kb_id).limit(1)
    )
    if has_docs is not None:
        raise HTTPException(
            status_code=409,
            detail="Knowledge base has documents; delete them first",
        )
    db.delete(kb)
    db.commit()
```

**Step 2: Router**

```python
# src/rag/knowledge_bases/router.py
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from rag.deps import get_db
from rag.knowledge_bases import service
from rag.knowledge_bases.schemas import (
    KnowledgeBaseCreate,
    KnowledgeBaseRead,
    KnowledgeBaseUpdate,
)

router = APIRouter(prefix="/api/v1/knowledge-bases", tags=["knowledge-bases"])


@router.post("", response_model=KnowledgeBaseRead, status_code=status.HTTP_201_CREATED)
def create_kb(
    body: KnowledgeBaseCreate,
    db: Annotated[Session, Depends(get_db)],
):
    return service.create_knowledge_base(db, body)


@router.get("", response_model=list[KnowledgeBaseRead])
def list_kbs(db: Annotated[Session, Depends(get_db)]):
    return service.list_knowledge_bases(db)


@router.get("/{kb_id}", response_model=KnowledgeBaseRead)
def get_kb(kb_id: int, db: Annotated[Session, Depends(get_db)]):
    return service.get_knowledge_base(db, kb_id)


@router.put("/{kb_id}", response_model=KnowledgeBaseRead)
def update_kb(
    kb_id: int,
    body: KnowledgeBaseUpdate,
    db: Annotated[Session, Depends(get_db)],
):
    return service.update_knowledge_base(db, kb_id, body)


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_kb(kb_id: int, db: Annotated[Session, Depends(get_db)]):
    service.delete_knowledge_base(db, kb_id)
```

Include in `main.py`: `app.include_router(kb_router)`.

**Step 3: Write API tests (TDD preferred: write tests first if iterating)**

Cover:
- create returns 201
- list contains created
- get 404 for missing
- update name
- duplicate name → 409
- delete empty KB → 204
- delete KB with category → 409

Use TestClient; clean up created rows in fixture teardown or use transaction rollback fixture.

**Step 4: Run tests**

Run: `uv run pytest tests/knowledge_bases/ -v`  
Expected: PASS

**Step 5: Commit**

```bash
git add src/rag/knowledge_bases/ src/rag/main.py tests/knowledge_bases/
git commit -m "feat: knowledge base CRUD API"
```

---

### Task 4: Category schemas + create/get service with rules

**Files:**
- Create: `src/rag/categories/__init__.py`
- Create: `src/rag/categories/schemas.py`
- Create: `src/rag/categories/service.py`
- Create: `tests/categories/test_create_rules.py`

**Step 1: Write failing tests for create rules**

Cases:
- L1 create with `parent_id=null` OK
- L2 under L1 same KB OK
- L2 under L2 → 400 (depth)
- L2 parent in other KB → 400
- sibling duplicate name → 409
- missing KB → 404

**Step 2: Schemas**

```python
# src/rag/categories/schemas.py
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
    parent_id: int | None = None  # use model with explicit null handling if needed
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
```

**Step 3: Implement `create_category` with validations**

Validation helpers:
- `_get_category_or_404`
- `_assert_parent_valid(db, kb_id, parent_id)` — parent exists, same KB, parent is L1
- `_assert_sibling_name_unique(db, kb_id, parent_id, name, exclude_id=None)`

**Step 4: Run tests → PASS → Commit**

```bash
git add src/rag/categories/ tests/categories/
git commit -m "feat: category create service with hierarchy rules"
```

---

### Task 5: Category tree list + update/delete + router

**Files:**
- Modify: `src/rag/categories/service.py`
- Create: `src/rag/categories/router.py`
- Modify: `src/rag/main.py`
- Create: `tests/categories/test_api.py`

**Step 1: Failing tests**

- Tree shape with nested `children`
- Sort by `sort_order` then `id`
- Update rename / reparent with cycle and depth checks
- Delete with children → 409
- Delete with document → 409
- Delete leaf → 204/200

**Step 2: `list_category_tree`**

```python
def list_category_tree(db: Session, knowledge_base_id: int) -> list[CategoryTreeNode]:
    # ensure KB exists
    rows = db.scalars(
        select(KnowledgeCategory)
        .where(KnowledgeCategory.knowledge_base_id == knowledge_base_id)
        .order_by(KnowledgeCategory.sort_order, KnowledgeCategory.id)
    ).all()
    by_parent: dict[int | None, list] = {}
    for row in rows:
        by_parent.setdefault(row.parent_id, []).append(row)

    def build(parent_id: int | None) -> list[CategoryTreeNode]:
        nodes = []
        for row in by_parent.get(parent_id, []):
            node = CategoryTreeNode.model_validate(row)
            node.children = build(row.id)
            nodes.append(node)
        return nodes

    return build(None)
```

**Step 3: Update + delete**

Update:
- If changing `parent_id`: no self, no descendant, parent must be L1 same KB, result depth ≤ 2
- Sibling name uniqueness

Delete:
- children exist → 409
- `Document.category_id == id` exists → 409
- else physical delete

**Step 4: Router under `/api/v1/knowledge-categories`**

Query param `knowledge_base_id: int` required on list.

**Step 5: Run tests → PASS → Commit**

```bash
git add src/rag/categories/ src/rag/main.py tests/categories/
git commit -m "feat: category tree CRUD API"
```

---

### Task 6: Demo seed script (optional but useful)

**Files:**
- Create: `src/rag/scripts/seed_express_categories.py`

**Step 1: Script creates**

1. KB named `快递运营知识库` (idempotent: skip if name exists)
2. Level-1 + Level-2 categories from the approved express-ops taxonomy

**Step 2: Run manually**

Run: `uv run python -m rag.scripts.seed_express_categories`  
Expected: prints created IDs / "already exists"

**Step 3: Commit**

```bash
git add src/rag/scripts/seed_express_categories.py
git commit -m "chore: seed express-ops demo knowledge categories"
```

---

### Task 7: Smoke verification

**Step 1: Ensure migrations applied**

Run: `uv run alembic upgrade head`

**Step 2: Start API**

Run: `uv run uvicorn rag.main:app --reload`

**Step 3: Manual curl checklist**

- Create KB → list → update → create L1/L2 → get tree → delete blockers → delete leaf → delete empty KB

**Step 4: Full test suite**

Run: `uv run pytest tests/knowledge_bases tests/categories tests/test_health.py -v`  
Expected: all PASS

---

## Notes for implementer

- Prefer TDD: write the failing test before service/router code for each behavior.
- Do not reintroduce tenant / API key auth.
- Do not implement document upload in this plan.
- Keep HTTPException in service layer for now (YAGNI on custom exception types).
- `CategoryUpdate.parent_id`: if clearing parent (promote to L1) is needed, use a sentinel or separate endpoint; v1 may disallow clearing parent unless explicitly tested—default: allow `parent_id: null` only when updating to L1 and category has no children that would become depth>2 (L2 children would become invalid under a moved node). Simplest v1 rule: **disallow moving a category that has children**; only reparent leaf categories.
