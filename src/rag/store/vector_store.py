import hashlib
import uuid

from FlagEmbedding import BGEM3FlagModel
from langchain_core.documents import Document
from qdrant_client import QdrantClient, models

from rag.utils.config import Config
from rag.retrieval.reranker import rerank_documents


# =========================
# 1. 基础配置
# =========================

QDRANT_URL = "http://localhost:6333"

VECTOR_SIZE = 1024

COLLECTION_NAME = f"{Config.COLLECTION_NAME}_hybrid"

# 每批检查多少个 Point 是否存在
RETRIEVE_BATCH_SIZE = 256


# =========================
# 2. 初始化 BGE-M3
# =========================

_embedding_model = None


def get_embeddings():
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
# 3. 获取 Qdrant 客户端
# =========================


def get_client():
    return QdrantClient(url=QDRANT_URL)


# =========================
# 4. 创建向量集合
# =========================


def ensure_collection(client, name):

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
    """
    根据 Chunk 内容生成 SHA256。

    相同内容生成相同 Hash。
    """

    normalized_content = content.strip()

    return hashlib.sha256(normalized_content.encode("utf-8")).hexdigest()


# =========================
# 6. SHA256 转确定性 UUID
# =========================


def generate_point_id(content_hash: str) -> str:
    """
    将 SHA256 转换为确定性 UUID。

    相同 Hash 永远生成相同 UUID。
    满足 Qdrant Point ID 的 UUID 格式要求。
    """

    return str(
        uuid.uuid5(
            uuid.NAMESPACE_URL,
            content_hash,
        )
    )


# =========================
# 7. Sparse 转换
# =========================


def to_sparse_vector(lexical_weights):

    # BGE-M3 输出：
    # {token_id: weight}

    # Qdrant 需要：
    # indices + values

    items = sorted(lexical_weights.items())

    return models.SparseVector(
        indices=[int(token_id) for token_id, _ in items],
        values=[float(weight) for _, weight in items],
    )


# =========================
# 8. 批量检查已存在的 Point
# =========================


def get_existing_point_ids(client, point_ids):
    """
    批量查询 Qdrant 中已经存在的 Point ID。
    """

    existing_ids = set()

    # 分批查询，避免一次传入太多 ID
    for start in range(
        0,
        len(point_ids),
        RETRIEVE_BATCH_SIZE,
    ):
        batch_ids = point_ids[start : start + RETRIEVE_BATCH_SIZE]

        existing_points = client.retrieve(
            collection_name=COLLECTION_NAME,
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

    if not documents:
        print("没有文档需要存入向量库")
        return

    client = get_client()

    ensure_collection(
        client,
        COLLECTION_NAME,
    )

    # ---------------------------------
    # 第一步：计算每个 Chunk 的 SHA256
    # ---------------------------------

    document_hashes = [generate_content_hash(doc.page_content) for doc in documents]

    # ---------------------------------
    # 第二步：生成确定性 UUID
    # ---------------------------------

    document_ids = [generate_point_id(content_hash) for content_hash in document_hashes]

    # ---------------------------------
    # 第三步：去除本批次内部的重复 Chunk
    # ---------------------------------

    unique_documents = []
    unique_hashes = []
    unique_ids = []

    seen_hashes = set()

    for doc, content_hash, point_id in zip(
        documents,
        document_hashes,
        document_ids,
    ):
        if content_hash in seen_hashes:
            continue

        seen_hashes.add(content_hash)

        unique_documents.append(doc)
        unique_hashes.append(content_hash)
        unique_ids.append(point_id)

    # ---------------------------------
    # 第四步：查询 Qdrant 中已经存在的数据
    # ---------------------------------

    existing_ids = get_existing_point_ids(
        client,
        unique_ids,
    )

    # ---------------------------------
    # 第五步：过滤已经入库的 Chunk
    # ---------------------------------

    new_documents = []
    new_hashes = []
    new_ids = []

    for doc, content_hash, point_id in zip(
        unique_documents,
        unique_hashes,
        unique_ids,
    ):
        if point_id in existing_ids:
            continue

        new_documents.append(doc)
        new_hashes.append(content_hash)
        new_ids.append(point_id)

    # 统计结果
    skipped_count = len(documents) - len(new_documents)

    print(f"本次输入 Chunk：{len(documents)} 条")
    print(f"去重后待检查：{len(unique_documents)} 条")
    print(f"跳过重复 Chunk：{skipped_count} 条")
    print(f"准备新增 Chunk：{len(new_documents)} 条")

    if not new_documents:
        print("所有 Chunk 都已经存在，无需重复入库")
        return

    # ---------------------------------
    # 第六步：只对新增 Chunk 计算 Embedding
    # ---------------------------------

    model = get_embeddings()

    texts = [doc.page_content for doc in new_documents]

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
    # 第七步：构造 Qdrant Points
    # ---------------------------------

    points = []

    for doc, content_hash, point_id, dense_vec, sparse_vec in zip(
        new_documents,
        new_hashes,
        new_ids,
        dense_vectors,
        sparse_vectors,
    ):
        points.append(
            models.PointStruct(
                id=point_id,
                vector={
                    "dense": dense_vec.tolist(),
                    "sparse": to_sparse_vector(sparse_vec),
                },
                payload={
                    "page_content": doc.page_content,
                    "metadata": {
                        **doc.metadata,
                        "content_hash": content_hash,
                    },
                },
            )
        )

    # ---------------------------------
    # 第八步：写入 Qdrant
    # ---------------------------------

    client.upsert(
        collection_name=COLLECTION_NAME,
        points=points,
    )

    print(f"成功新增 {len(points)} 个 Chunk")


# =========================
# 10. Dense + Sparse 混合检索
# =========================


def hybrid_search(query, top_k=5):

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

    # 两路召回 + RRF 融合
    result = client.query_points(
        collection_name=COLLECTION_NAME,
        prefetch=[
            # Dense 语义检索
            models.Prefetch(
                query=dense_query.tolist(),
                using="dense",
                limit=20,
            ),
            # Sparse 关键词检索
            models.Prefetch(
                query=sparse_query,
                using="sparse",
                limit=20,
            ),
        ],
        # RRF 融合
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=top_k,
        with_payload=True,
    )

    # 转换成 LangChain Document
    return [
        Document(
            page_content=hit.payload["page_content"],
            metadata={
                **hit.payload.get("metadata", {}),
                "score": hit.score,
            },
        )
        for hit in result.points
    ]


# =========================
# 11. 混合检索 + Rerank
# =========================


def hybrid_search_with_rerank(
    query,
    recall_top_k=20,
    rerank_top_k=5,
):
    """
    完整检索流程：

    1. Dense + Sparse 双路召回
    2. RRF 融合
    3. BGE Reranker 重排
    4. 返回最终 Top K
    """

    # 第一步：混合检索召回
    recall_documents = hybrid_search(
        query=query,
        top_k=recall_top_k,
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


# client = get_client()
# client.delete_collection(collection_name="rag_knowledge")
# print(client.get_collections())
