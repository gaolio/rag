from FlagEmbedding import FlagReranker
from langchain_core.documents import Document

# =========================
# 1. 模型配置
# =========================

RERANKER_MODEL_NAME = "BAAI/bge-reranker-v2-m3"

# 是否使用 FP16
# Apple Silicon Mac 优先使用 False，保证兼容性
USE_FP16 = False


# =========================
# 2. 初始化 Reranker
# =========================

_reranker_model = None


def get_reranker():
    """
    获取 Reranker 模型。

    使用全局变量缓存模型：
    第一次调用时加载模型；
    后续调用直接复用，不重复加载。
    """

    global _reranker_model

    if _reranker_model is None:
        print(f"正在加载 Reranker 模型：{RERANKER_MODEL_NAME}")

        _reranker_model = FlagReranker(
            RERANKER_MODEL_NAME,
            use_fp16=USE_FP16,
        )

        print("Reranker 模型加载成功")

    return _reranker_model


# =========================
# 3. 文档重排
# =========================


def rerank_documents(
    query: str,
    documents: list[Document],
    top_k: int = 5,
    batch_size: int = 8,
    score_threshold: float = 0.5,
):
    """用 BGE Reranker 对召回文档打分并返回 Top-K。

    Args:
        query: 用户查询。
        documents: 召回文档列表。
        top_k: 返回条数。
        batch_size: 打分批大小。
        score_threshold: 低于该分的文档丢弃。

    Returns:
        按 rerank_score 降序的文档列表。
    """
    if not documents:
        print("没有文档需要重排")
        return []

    if top_k <= 0:
        return []

    reranker = get_reranker()

    pairs = [[query, doc.page_content] for doc in documents]

    scores = reranker.compute_score(
        pairs,
        batch_size=batch_size,
        normalize=True,
    )

    if isinstance(scores, (int, float)):
        scores = [scores]

    scored_documents = []

    for doc, score in zip(documents, scores):
        score = float(score)

        if score < score_threshold:
            continue

        new_doc = Document(
            page_content=doc.page_content,
            metadata={
                **doc.metadata,
                "rerank_score": score,
            },
        )

        scored_documents.append(new_doc)

    scored_documents.sort(
        key=lambda doc: doc.metadata["rerank_score"],
        reverse=True,
    )

    return scored_documents[:top_k]
