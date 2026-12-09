from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from langchain_core.documents import Document

from rag.core.services import ask_service


def _doc(content: str, *, document_id: str, chunk_id: str, score: float) -> Document:
    return Document(
        page_content=content,
        metadata={
            "document_id": document_id,
            "chunk_id": chunk_id,
            "score": score,
            "tenant_id": "t1",
            "kb_id": "kb1",
        },
    )


def test_ask_returns_answer_and_sources_with_citation_id(monkeypatch):
    retrieved = [
        _doc("Alpha facts about widgets.", document_id="d1", chunk_id="c1", score=0.9),
        _doc("Beta notes on gadgets.", document_id="d2", chunk_id="c2", score=0.7),
    ]
    retrieve = MagicMock(return_value=retrieved)
    monkeypatch.setattr(
        "rag.core.services.ask_service.hybrid_search_with_rerank",
        retrieve,
    )

    llm = MagicMock()
    llm.generate.return_value = {
        "text": "Widgets are covered in [1]. Gadgets in [2].",
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        "raw": {},
    }
    monkeypatch.setattr(
        "rag.core.services.ask_service.get_llm_provider",
        lambda: llm,
    )

    result = ask_service.ask(
        question="What about widgets?",
        tenant_id="t1",
        kb_id="kb1",
        top_k=5,
    )

    retrieve.assert_called_once()
    call_kwargs = retrieve.call_args.kwargs
    assert call_kwargs["tenant_id"] == "t1"
    assert call_kwargs["kb_id"] == "kb1"
    assert call_kwargs.get("rerank_top_k") == 5 or retrieve.call_args.args

    llm.generate.assert_called_once()
    messages = llm.generate.call_args.args[0]
    prompt_blob = " ".join(m["content"] for m in messages)
    assert "[1]" in prompt_blob
    assert "[2]" in prompt_blob
    assert "Alpha facts" in prompt_blob

    assert result["answer"] == "Widgets are covered in [1]. Gadgets in [2]."
    assert len(result["sources"]) == 2
    assert result["sources"][0]["citation_id"] == "1"
    assert result["sources"][0]["document_id"] == "d1"
    assert result["sources"][0]["chunk_id"] == "c1"
    assert result["sources"][0]["content"] == "Alpha facts about widgets."
    assert result["sources"][1]["citation_id"] == "2"
    assert result["question"] == "What about widgets?"
    assert result.get("request_id")
    assert isinstance(result["request_id"], str)


def test_token_budget_drops_lowest_score_chunks(monkeypatch):
    # Three chunks; with a tiny budget only the highest-score ones should remain.
    retrieved = [
        _doc("HIGH " + ("x" * 40), document_id="d1", chunk_id="c1", score=0.95),
        _doc("MID " + ("y" * 40), document_id="d2", chunk_id="c2", score=0.80),
        _doc("LOW " + ("z" * 40), document_id="d3", chunk_id="c3", score=0.10),
    ]
    monkeypatch.setattr(
        "rag.core.services.ask_service.hybrid_search_with_rerank",
        MagicMock(return_value=retrieved),
    )

    captured: dict = {}

    def fake_generate(messages, **_kwargs):
        captured["messages"] = messages
        return {
            "text": "ok",
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            "raw": {},
        }

    llm = SimpleNamespace(generate=fake_generate)
    monkeypatch.setattr(
        "rag.core.services.ask_service.get_llm_provider",
        lambda: llm,
    )
    monkeypatch.setattr(ask_service, "CONTEXT_TOKEN_BUDGET", 30)

    result = ask_service.ask(
        question="q",
        tenant_id="t1",
        kb_id="kb1",
        top_k=5,
    )

    prompt_blob = " ".join(m["content"] for m in captured["messages"])
    assert "HIGH" in prompt_blob
    assert "LOW" not in prompt_blob
    # Lowest-score chunk dropped from sources too
    citation_contents = [s["content"] for s in result["sources"]]
    assert all("LOW" not in c for c in citation_contents)
    assert len(result["sources"]) < 3
