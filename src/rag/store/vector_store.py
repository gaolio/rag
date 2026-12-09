import hashlib
import uuid
from typing import Any

from FlagEmbedding import BGEM3FlagModel
from langchain_core.documents import Document
from qdrant_client import QdrantClient, models

from rag.retrieval.reranker import rerank_documents
from rag.utils.config import Config

# =========================
# 1. 基础配置
# =========================

VECTOR_SIZE = 1024

# 每批检查多少个 Point 是否存在
RETRIEVE_BATCH_SIZE = 256

_REQUIRED_DOC_META = (
    "tenant_id",
    "kb_id",
    "document_id",
    "version",
    "chunk_index",
)


# =========================
# 2. 初始化 BGE-M3
# =========================

_embedding_model = None


def get_embeddings():
    """获取全局缓存的 BGE-M3 嵌入模型。"""
    global _embedding_model

    if _embedding_model is None:
        print("正在加载 BGE-M3 模型...")

        _embedding_model = BGEM3FlagModel(
            "BAAI/bge-m3",
            use_fp16=False,
        )

        print("BGE-M3 模型加载成功")

    return _embedding_model


# =========================
# 3. 获取 Qdrant 客户端 / collection
# =========================


def get_collection_name() -> str:
    """返回配置的 Qdrant collection 名称。"""
    return Config.QDRANT_COLLECTION


def get_client() -> QdrantClient:
    """创建并返回 Qdrant 客户端。"""
    return QdrantClient(url=Config.QDRANT_URL)


# =========================
# 4. 创建向量集合
# =========================


def ensure_collection(client, name):
    """若不存在则创建 dense+sparse 向量集合。"""
    if client.collection_exists(name):
        return

    client.create_collection(
        collection_name=name,
        # Dense 向量配置
        vectors_config={
            "dense": models.VectorParams(
                size=VECTOR_SIZE,
                distance=models.Distance.COSINE,
            )
        },
        # Sparse 向量配置
        sparse_vectors_config={"sparse": models.SparseVectorParams()},
    )

    print(f"集合创建成功：{name}")


# =========================
# 5. SHA256 内容 Hash
# =========================


def generate_content_hash(content: str) -> str:
    """根据 Chunk 内容生成 SHA256（相同内容相同 Hash）。"""

    normalized_content = content.strip()

    return hashlib.sha256(normalized_content.encode("utf-8")).hexdigest()


# =========================
# 6. 确定性 Point ID / Payload / Filter
# =========================


def generate_point_id(
    document_id: str,
    chunk_index: int,
    version: int,
) -> str:
    """生成确定性 Point ID（uuid5 of document_id:chunk_index:version）。"""

    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"{document_id}:{chunk_index}:{version}",
        )
    )


def build_point_payload(
    *,
    tenant_id: str,
    kb_id: str,
    document_id: str,
    version: int,
    chunk_id: str,
    chunk_index: int,
    page_content: str,
    metadata: dict,
    content_hash: str,
) -> dict[str, Any]:
    """构造 chunk 对应的标准 Qdrant payload。"""

    return {
        "tenant_id": tenant_id,
        "kb_id": kb_id,
        "document_id": document_id,
        "version": version,
        "chunk_id": chunk_id,
        "chunk_index": chunk_index,
        "page_content": page_content,
        "metadata": dict(metadata) if metadata else {},
        "content_hash": content_hash,
    }


def build_kb_filter(*, tenant_id: str, kb_id: str) -> models.Filter:
    """构建强制的 tenant_id + kb_id 检索过滤条件。"""

    if not tenant_id:
        raise ValueError("tenant_id is required for vector search filters")
    if not kb_id:
        raise ValueError("kb_id is required for vector search filters")

    return models.Filter(
        must=[
            models.FieldCondition(
                key="tenant_id",
                match=models.MatchValue(value=tenant_id),
            ),
            models.FieldCondition(
                key="kb_id",
                match=models.MatchValue(value=kb_id),
            ),
        ]
    )


def _require_doc_metadata(doc: Document) -> dict[str, Any]:
    """校验文档 metadata 含向量入库所需字段。"""
    meta = doc.metadata or {}
    missing = [k for k in _REQUIRED_DOC_META if meta.get(k) in (None, "")]
    if missing:
        raise ValueError(
            f"Document metadata missing required fields for vector upsert: {missing}"
        )
    return meta


# =========================
# 7. Sparse 转换
# =========================


def to_sparse_vector(lexical_weights):

    # BGE-M3 输出：
    # {token_id: weight}

    # Qdrant 需要：
    # indices + values

    """将 BGE-M3 lexical_weights 转为 Qdrant SparseVector。"""
    items = sorted(lexical_weights.items())

    return models.SparseVector(
        indices=[int(token_id) for token_id, _ in items],
        values=[float(weight) for _, weight in items],
    )


# =========================
# 8. 批量检查已存在的 Point
# =========================


def get_existing_point_ids(client, point_ids):
    """批量查询 Qdrant 中已存在的 Point ID。"""

    existing_ids = set()
    collection = get_collection_name()

    # 分批查询，避免一次传入太多 ID
    for start in range(
        0,
        len(point_ids),
        RETRIEVE_BATCH_SIZE,
    ):
        batch_ids = point_ids[start : start + RETRIEVE_BATCH_SIZE]

        existing_points = client.retrieve(
            collection_name=collection,
            ids=batch_ids,
            with_payload=False,
        )

        for point in existing_points:
            existing_ids.add(str(point.id))

    return existing_ids


# =========================
# 9. 文档入库
# =========================


def save_to_vector_store(documents):
    """将文档块嵌入并 upsert 到 Qdrant（跳过已存在 Point）。"""
    if not documents:
        print("没有文档需要存入向量库")
        return

    client = get_client()
    collection = get_collection_name()

    ensure_collection(
        client,
        collection,
    )

    # ---------------------------------
    # 第一步：校验 metadata，生成 Point ID / hash / payload keys
    # ---------------------------------

    prepared: list[tuple[Document, str, str, dict[str, Any]]] = []

    for doc in documents:
        meta = _require_doc_metadata(doc)
        document_id = str(meta["document_id"])
        chunk_index = int(meta["chunk_index"])
        version = int(meta["version"])
        content_hash = generate_content_hash(doc.page_content)
        point_id = generate_point_id(document_id, chunk_index, version)
        prepared.append((doc, content_hash, point_id, meta))

    # ---------------------------------
    # 第二步：本批次按 point_id 去重
    # ---------------------------------

    unique_prepared: list[tuple[Document, str, str, dict[str, Any]]] = []
    seen_ids: set[str] = set()

    for item in prepared:
        point_id = item[2]
        if point_id in seen_ids:
            continue
        seen_ids.add(point_id)
        unique_prepared.append(item)

    # ---------------------------------
    # 第三步：查询已存在 Point（同 version 重试可跳过 embed）
    # ---------------------------------

    existing_ids = get_existing_point_ids(
        client,
        [point_id for _, _, point_id, _ in unique_prepared],
    )

    new_items = [
        item for item in unique_prepared if item[2] not in existing_ids
    ]

    skipped_count = len(documents) - len(new_items)

    print(f"本次输入 Chunk：{len(documents)} 条")
    print(f"去重后待检查：{len(unique_prepared)} 条")
    print(f"跳过重复 Chunk：{skipped_count} 条")
    print(f"准备新增 Chunk：{len(new_items)} 条")

    if not new_items:
        print("所有 Chunk 都已经存在，无需重复入库")
        return

    # ---------------------------------
    # 第四步：只对新增 Chunk 计算 Embedding
    # ---------------------------------

    model = get_embeddings()

    texts = [doc.page_content for doc, _, _, _ in new_items]

    output = model.encode(
        texts,
        batch_size=8,
        max_length=8192,
        return_dense=True,
        return_sparse=True,
        return_colbert_vecs=False,
    )

    dense_vectors = output["dense_vecs"]
    sparse_vectors = output["lexical_weights"]

    # ---------------------------------
    # 第五步：构造 Qdrant Points
    # ---------------------------------

    points = []

    for (doc, content_hash, point_id, meta), dense_vec, sparse_vec in zip(
        new_items,
        dense_vectors,
        sparse_vectors,
    ):
        document_id = str(meta["document_id"])
        chunk_index = int(meta["chunk_index"])
        version = int(meta["version"])
        chunk_id = meta.get("chunk_id") or f"{document_id}:{chunk_index}"

        # Strip structured keys from nested metadata copy
        nested_meta = {
            k: v
            for k, v in meta.items()
            if k
            not in {
                "tenant_id",
                "kb_id",
                "document_id",
                "version",
                "chunk_id",
                "chunk_index",
                "content_hash",
            }
        }

        payload = build_point_payload(
            tenant_id=str(meta["tenant_id"]),
            kb_id=str(meta["kb_id"]),
            document_id=document_id,
            version=version,
            chunk_id=str(chunk_id),
            chunk_index=chunk_index,
            page_content=doc.page_content,
            metadata=nested_meta,
            content_hash=content_hash,
        )

        points.append(
            models.PointStruct(
                id=point_id,
                vector={
                    "dense": dense_vec.tolist(),
                    "sparse": to_sparse_vector(sparse_vec),
                },
                payload=payload,
            )
        )

    # ---------------------------------
    # 第六步：写入 Qdrant
    # ---------------------------------

    client.upsert(
        collection_name=collection,
        points=points,
    )

    print(f"成功新增 {len(points)} 个 Chunk")


# =========================
# 10. Delete / purge helpers
# =========================


def delete_document_points(
    document_id: str,
    *,
    client: QdrantClient | None = None,
) -> None:
    """删除指定 document_id 的全部向量点。"""

    if not document_id:
        raise ValueError("document_id is required")

    qdrant = client or get_client()
    qdrant.delete(
        collection_name=get_collection_name(),
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    )
                ]
            )
        ),
    )


def purge_old_versions(
    document_id: str,
    current_version: int,
    *,
    client: QdrantClient | None = None,
) -> None:
    """删除 document_id 下 version 小于当前版本的旧点。"""

    if not document_id:
        raise ValueError("document_id is required")
    if current_version is None:
        raise ValueError("current_version is required")

    qdrant = client or get_client()
    qdrant.delete(
        collection_name=get_collection_name(),
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="document_id",
                        match=models.MatchValue(value=document_id),
                    ),
                    models.FieldCondition(
                        key="version",
                        range=models.Range(lt=current_version),
                    ),
                ]
            )
        ),
    )


# =========================
# 11. Dense + Sparse 混合检索
# =========================


def hybrid_search(
    query,
    top_k=5,
    *,
    tenant_id: str | None = None,
    kb_id: str | None = None,
):
    """Dense + Sparse 双路召回并以 RRF 融合。"""
    query_filter = build_kb_filter(tenant_id=tenant_id or "", kb_id=kb_id or "")

    client = get_client()

    model = get_embeddings()

    # 用户问题同时生成 Dense 和 Sparse
    output = model.encode(
        [query],
        return_dense=True,
        return_sparse=True,
        return_colbert_vecs=False,
    )

    dense_query = output["dense_vecs"][0]

    sparse_query = to_sparse_vector(output["lexical_weights"][0])

    # 两路召回 + RRF 融合（强制 tenant/kb filter）
    result = client.query_points(
        collection_name=get_collection_name(),
        prefetch=[
            # Dense 语义检索
            models.Prefetch(
                query=dense_query.tolist(),
                using="dense",
                limit=20,
                filter=query_filter,
            ),
            # Sparse 关键词检索
            models.Prefetch(
                query=sparse_query,
                using="sparse",
                limit=20,
                filter=query_filter,
            ),
        ],
        # RRF 融合
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        query_filter=query_filter,
        limit=top_k,
        with_payload=True,
    )

    # 转换成 LangChain Document
    documents = []
    for hit in result.points:
        payload = hit.payload or {}
        nested = dict(payload.get("metadata") or {})
        documents.append(
            Document(
                page_content=payload.get("page_content", ""),
                metadata={
                    **nested,
                    "tenant_id": payload.get("tenant_id"),
                    "kb_id": payload.get("kb_id"),
                    "document_id": payload.get("document_id"),
                    "version": payload.get("version"),
                    "chunk_id": payload.get("chunk_id"),
                    "chunk_index": payload.get("chunk_index"),
                    "content_hash": payload.get("content_hash"),
                    "score": hit.score,
                },
            )
        )
    return documents


# =========================
# 12. 混合检索 + Rerank
# =========================


def hybrid_search_with_rerank(
    query,
    recall_top_k=20,
    rerank_top_k=5,
    *,
    tenant_id: str | None = None,
    kb_id: str | None = None,
):
    """完整检索：双路召回、RRF 融合、Reranker 重排后返回 Top-K。"""

    # 第一步：混合检索召回
    recall_documents = hybrid_search(
        query=query,
        top_k=recall_top_k,
        tenant_id=tenant_id,
        kb_id=kb_id,
    )

    print(f"混合检索召回：{len(recall_documents)} 条")

    # 第二步：Reranker 重排
    reranked_documents = rerank_documents(
        query=query,
        documents=recall_documents,
        top_k=rerank_top_k,
    )

    print(f"Rerank 重排后：{len(reranked_documents)} 条")

    return reranked_documents
