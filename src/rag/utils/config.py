import os
from pathlib import Path
from typing import ClassVar

from dotenv import load_dotenv

# 加载 .env 文件

load_dotenv()


class Config:
    """集中管理项目配置"""

    # 知识库目录，支持相对路径或绝对路径
    KNOWLEDGE_DIR = Path(os.getenv("KNOWLEDGE_DIR", "data/knowledge"))

    # 切分参数
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

    # 标题层级配置
    HEADERS_TO_SPLIT_ON: ClassVar[list[tuple[str, str]]] = [
        ("#", "Header 1"),
        ("##", "Header 2"),
        ("###", "Header 3"),
    ]

    # Embedding 配置
    EMBEDDING_MODEL_NAME = os.getenv(
        "EMBEDDING_MODEL_NAME", "text-embedding-3-small"
    )  # 或 "BAAI/bge-m3"
    EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")  # cpu 或 cuda

    # 向量数据库配置 (以 Chroma 为例)
    VECTOR_STORE_PATH = Path(os.getenv("VECTOR_STORE_PATH", "data/vector_store"))
    COLLECTION_NAME = os.getenv("COLLECTION_NAME", "rag_knowledge")

    @staticmethod
    def resolve_path(path: Path) -> Path:
        """解析路径，如果是相对路径则基于当前工作目录"""
        if not path.is_absolute():
            return Path.cwd() / path
        return path.resolve()
