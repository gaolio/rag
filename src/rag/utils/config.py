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

    # 向量数据库配置 (Chroma — deprecated; prefer Qdrant)
    VECTOR_STORE_PATH = Path(os.getenv("VECTOR_STORE_PATH", "data/vector_store"))
    COLLECTION_NAME = os.getenv("COLLECTION_NAME", "rag_knowledge")

    # Database
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./data/app.db")

    # Redis / Celery
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Qdrant
    QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
    QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "rag_chunks")

    # Uploads
    UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "data/uploads"))

    # LLM
    LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    # Langfuse (optional observability)
    LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
    LANGFUSE_HOST = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    # API key hashing (optional)
    API_KEY_HASH_PEPPER = os.getenv("API_KEY_HASH_PEPPER", "")

    @staticmethod
    def resolve_path(path: Path) -> Path:
        """解析路径，如果是相对路径则基于当前工作目录"""
        if not path.is_absolute():
            return Path.cwd() / path
        return path.resolve()
