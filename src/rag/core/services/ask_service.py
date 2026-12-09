from __future__ import annotations

import uuid
from typing import Any

from langchain_core.documents import Document

from rag.core.llm.factory import get_llm_provider
from rag.core.obs.langfuse import get_tracer
from rag.store.vector_store import hybrid_search_with_rerank

# Rough char→token estimate for budget trimming (no tokenizer dependency).
_CHARS_PER_TOKEN = 4
CONTEXT_TOKEN_BUDGET = 3000

_SYSTEM_PROMPT = (
    "You are a helpful RAG assistant. Answer the user using only the provided "
    "context snippets. Cite evidence with bracket markers like [1], [2] that "
    "match the snippet numbers. If the context is insufficient, say you do not "
    "know."
)


def estimate_tokens(text: str) -> int:
    """按字符数粗略估算 token 数（约 4 字/token）。"""
    if not text:
        return 0
    return max(1, (len(text) + _CHARS_PER_TOKEN - 1) // _CHARS_PER_TOKEN)


def _doc_score(doc: Document) -> float:
    """从文档 metadata 读取 score / rerank_score。"""
    meta = doc.metadata or {}
    score = meta.get("score")
    if score is None:
        score = meta.get("rerank_score")
    try:
        return float(score)
    except (TypeError, ValueError):
        return 0.0


def trim_documents_to_budget(
    documents: list[Document],
    *,
    budget_tokens: int = CONTEXT_TOKEN_BUDGET,
    question: str = "",
) -> list[Document]:
    """按分数优先裁剪文档，使其落在 token 预算内。

    超预算时丢弃低分/靠后的块。
    """
    if not documents:
        return []

    # Reserve space for system + question framing.
    overhead = estimate_tokens(_SYSTEM_PROMPT) + estimate_tokens(question) + 64
    remaining = max(0, budget_tokens - overhead)

    ranked = sorted(documents, key=_doc_score, reverse=True)
    kept: list[Document] = []
    used = 0
    for doc in ranked:
        cost = estimate_tokens(f"[{len(kept) + 1}] {doc.page_content}")
        if kept and used + cost > remaining:
            continue
        if not kept and cost > remaining:
            # Always keep at least one chunk (truncated later in prompt if needed).
            kept.append(doc)
            used += min(cost, remaining)
            break
        kept.append(doc)
        used += cost

    # Restore original retrieval order among kept docs for stable citation ids.
    kept_ids = {id(d) for d in kept}
    return [d for d in documents if id(d) in kept_ids]


def build_context_prompt(documents: list[Document], question: str) -> list[dict[str, str]]:
    """将检索文档与问题组装为带引用编号的 chat messages。"""
    parts: list[str] = []
    for idx, doc in enumerate(documents, start=1):
        parts.append(f"[{idx}] {doc.page_content}")
    context = "\n\n".join(parts) if parts else "(no context)"
    user_content = (
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer with citations like [1] where appropriate."
    )
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def _source_from_doc(doc: Document, citation_id: str) -> dict[str, Any]:
    """把 Document 转为 API 用的 source 字典。"""
    meta = dict(doc.metadata or {})
    document_id = str(meta.get("document_id") or "")
    chunk_id = str(meta.get("chunk_id") or "")
    score = meta.get("score", meta.get("rerank_score"))
    source: dict[str, Any] = {
        "citation_id": citation_id,
        "document_id": document_id,
        "chunk_id": chunk_id,
        "content": doc.page_content,
        "metadata": meta,
    }
    if score is not None:
        try:
            source["score"] = float(score)
        except (TypeError, ValueError):
            pass
    return source


def _usage_details(usage: Any) -> dict[str, int] | None:
    """将提供商用量字段映射为 Langfuse 的 input/output。"""
    if not isinstance(usage, dict):
        return None
    details: dict[str, int] = {}
    prompt = usage.get("prompt_tokens", usage.get("input_tokens", usage.get("input")))
    completion = usage.get(
        "completion_tokens", usage.get("output_tokens", usage.get("output"))
    )
    try:
        if prompt is not None:
            details["input"] = int(prompt)
        if completion is not None:
            details["output"] = int(completion)
    except (TypeError, ValueError):
        return None
    return details or None


def ask(
    *,
    question: str,
    tenant_id: str,
    kb_id: str,
    top_k: int = 5,
    llm: Any | None = None,
    token_budget: int | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    """检索、组装带引用 prompt、调用 LLM，返回答案与来源。"""
    request_id = request_id or str(uuid.uuid4())
    tracer = get_tracer()
    metadata = {
        "tenant_id": tenant_id,
        "kb_id": kb_id,
        "request_id": request_id,
        "question": question,
    }

    try:
        with tracer.trace("ask", input=question, metadata=metadata) as root:
            # hybrid_search_with_rerank is one call → single retrieve span
            with root.span("retrieve", input=question, metadata=metadata) as retrieve:
                documents = hybrid_search_with_rerank(
                    query=question,
                    recall_top_k=max(20, top_k * 4),
                    rerank_top_k=top_k,
                    tenant_id=tenant_id,
                    kb_id=kb_id,
                )
                retrieve.update(output={"n_docs": len(documents)})

            budget = CONTEXT_TOKEN_BUDGET if token_budget is None else token_budget
            trimmed = trim_documents_to_budget(
                documents,
                budget_tokens=budget,
                question=question,
            )
            messages = build_context_prompt(trimmed, question)
            provider = llm or get_llm_provider()
            model_name = getattr(provider, "model", None) or getattr(
                provider, "model_name", None
            )

            with root.generation(
                "generate",
                input=messages,
                metadata=metadata,
                model=str(model_name) if model_name else None,
            ) as gen:
                result = provider.generate(messages, temperature=0.2)
                gen.update(
                    output=result.get("text"),
                    usage_details=_usage_details(result.get("usage")),
                )

            sources = [
                _source_from_doc(doc, str(idx))
                for idx, doc in enumerate(trimmed, start=1)
            ]
            payload = {
                "answer": result["text"],
                "question": question,
                "sources": sources,
                "usage": result.get("usage"),
                "request_id": request_id,
            }
            root.update(
                output={"answer": payload["answer"], "n_sources": len(sources)}
            )
            return payload
    finally:
        tracer.flush()
