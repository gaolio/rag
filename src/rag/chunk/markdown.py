from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from rag.utils.config import Config


def load_markdown_file(path: Path) -> str:
    """读取单个 Markdown 文件（utf-8，失败则回退 gbk）。"""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="gbk")


def load_markdown_files(directory: Path | None = None) -> list[tuple[Path, str]]:
    """加载目录下全部 Markdown 文件。

    Args:
        directory: 目标目录；默认使用 Config.KNOWLEDGE_DIR。

    Returns:
        (路径, 文本) 列表。
    """
    files = []
    target_dir = Config.resolve_path(directory or Config.KNOWLEDGE_DIR)

    if not target_dir.exists():
        raise FileNotFoundError(f"知识库目录不存在: {target_dir}")

    for md_file in sorted(target_dir.glob("*.md")):
        files.append((md_file, load_markdown_file(md_file)))
    return files


def split_markdown_content(text: str) -> list[Document]:
    """将 Markdown 文本按标题与长度切分为 Document 列表。"""
    md_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=Config.HEADERS_TO_SPLIT_ON,
        strip_headers=False,
    )
    sections = md_splitter.split_text(text)
    recursive_splitter = RecursiveCharacterTextSplitter(
        chunk_size=Config.CHUNK_SIZE,
        chunk_overlap=Config.CHUNK_OVERLAP,
        separators=["\n```\n", "\n|", "\n\n", "\n", "。", " "],
    )
    final_chunks = []
    for sec in sections:
        if not sec.page_content.strip():
            continue
        if len(sec.page_content) <= Config.CHUNK_SIZE:
            final_chunks.append(sec)
        else:
            sub_chunks = recursive_splitter.split_text(sec.page_content)
            for sub in sub_chunks:
                if sub.strip():
                    final_chunks.append(
                        Document(page_content=sub, metadata=sec.metadata)
                    )
    return final_chunks


# files = load_markdown_files(Config.KNOWLEDGE_DIR)
# chunkResult = split_markdown_content(files[0][1])
# print(chunkResult, len(chunkResult))
