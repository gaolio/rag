"""Unit tests for Qdrant point id / payload / filter helpers (no BGE model load)."""

from __future__ import annotations

import uuid

import pytest
from qdrant_client import models

from rag.store.vector_store import (
    build_kb_filter,
    build_point_payload,
    generate_content_hash,
    generate_point_id,
)


def test_generate_point_id_is_uuid5_of_document_chunk_version():
    document_id = "doc-abc"
    chunk_index = 3
    version = 2
    expected = str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}:{chunk_index}:{version}")
    )
    assert generate_point_id(document_id, chunk_index, version) == expected
    # Deterministic
    assert generate_point_id(document_id, chunk_index, version) == expected
    # Different inputs → different ids
    assert generate_point_id(document_id, chunk_index, 1) != expected
    assert generate_point_id(document_id, 0, version) != expected


def test_build_point_payload_includes_required_fields():
    content = "  hello chunk  "
    content_hash = generate_content_hash(content)
    payload = build_point_payload(
        tenant_id="t1",
        kb_id="kb1",
        document_id="d1",
        version=2,
        chunk_id="d1:0",
        chunk_index=0,
        page_content=content,
        metadata={"Header 1": "Intro"},
        content_hash=content_hash,
    )
    assert payload["tenant_id"] == "t1"
    assert payload["kb_id"] == "kb1"
    assert payload["document_id"] == "d1"
    assert payload["version"] == 2
    assert payload["chunk_id"] == "d1:0"
    assert payload["chunk_index"] == 0
    assert payload["page_content"] == content
    assert payload["metadata"] == {"Header 1": "Intro"}
    assert payload["content_hash"] == content_hash


def test_build_kb_filter_requires_tenant_and_kb():
    with pytest.raises(ValueError, match="tenant_id"):
        build_kb_filter(tenant_id="", kb_id="kb1")
    with pytest.raises(ValueError, match="kb_id"):
        build_kb_filter(tenant_id="t1", kb_id="")
    with pytest.raises(ValueError, match="tenant_id"):
        build_kb_filter(tenant_id=None, kb_id="kb1")  # type: ignore[arg-type]


def test_build_kb_filter_uses_field_conditions():
    filt = build_kb_filter(tenant_id="t1", kb_id="kb1")
    assert isinstance(filt, models.Filter)
    assert filt.must is not None
    assert len(filt.must) == 2
    keys = {cond.key for cond in filt.must if isinstance(cond, models.FieldCondition)}
    assert keys == {"tenant_id", "kb_id"}


def test_hybrid_search_refuses_unfiltered(monkeypatch):
    """Calling hybrid_search without tenant_id/kb_id raises before model load."""
    from rag.store import vector_store as vs

    def _boom(*_a, **_k):
        raise AssertionError("embeddings must not be loaded for unfiltered search")

    monkeypatch.setattr(vs, "get_embeddings", _boom)
    monkeypatch.setattr(vs, "get_client", _boom)

    with pytest.raises(ValueError, match="tenant_id"):
        vs.hybrid_search("query only")
    with pytest.raises(ValueError, match="tenant_id|kb_id"):
        vs.hybrid_search("q", tenant_id="t1", kb_id="")
    with pytest.raises(ValueError, match="tenant_id|kb_id"):
        vs.hybrid_search("q", tenant_id="", kb_id="kb1")


def test_purge_old_versions_builds_version_lt_filter(monkeypatch):
    from rag.store import vector_store as vs

    calls: list[dict] = []

    class FakeClient:
        def delete(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(vs, "get_client", lambda: FakeClient())
    monkeypatch.setattr(vs, "get_collection_name", lambda: "rag_chunks")

    vs.purge_old_versions("doc-1", current_version=3)

    assert len(calls) == 1
    selector = calls[0]["points_selector"]
    assert isinstance(selector, models.FilterSelector)
    must = selector.filter.must
    assert must is not None
    by_key = {
        c.key: c
        for c in must
        if isinstance(c, models.FieldCondition)
    }
    assert by_key["document_id"].match.value == "doc-1"
    assert by_key["version"].range.lt == 3


def test_delete_document_points_filters_by_document_id(monkeypatch):
    from rag.store import vector_store as vs

    calls: list[dict] = []

    class FakeClient:
        def delete(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(vs, "get_client", lambda: FakeClient())
    monkeypatch.setattr(vs, "get_collection_name", lambda: "rag_chunks")

    vs.delete_document_points("doc-xyz")

    assert len(calls) == 1
    selector = calls[0]["points_selector"]
    assert isinstance(selector, models.FilterSelector)
    must = selector.filter.must
    assert must is not None
    cond = must[0]
    assert isinstance(cond, models.FieldCondition)
    assert cond.key == "document_id"
    assert cond.match.value == "doc-xyz"


@pytest.mark.integration
def test_qdrant_roundtrip_optional():
    """Optional live Qdrant check; skipped unless -m integration."""
    pytest.skip("optional integration; run against live Qdrant when needed")
