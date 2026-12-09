from __future__ import annotations

from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

from rag.utils.config import Config


def extract_pdf_text(path: Path) -> str:
    """Extract plain text from a PDF file using pypdf."""
    reader = PdfReader(str(path))
    parts: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            parts.append(text)
    return "\n\n".join(parts)


def split_pdf_content(text: str, *, source: str | None = None) -> list[Document]:
    """Split PDF text into chunks using Config.CHUNK_SIZE / CHUNK_OVERLAP."""
    if not text.strip():
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=Config.CHUNK_SIZE,
        chunk_overlap=Config.CHUNK_OVERLAP,
        separators=["\n\n", "\n", "。", " ", ""],
    )
    pieces = splitter.split_text(text)
    metadata: dict = {}
    if source:
        metadata["source"] = source
    return [
        Document(page_content=piece, metadata=dict(metadata))
        for piece in pieces
        if piece.strip()
    ]


def load_and_split_pdf(path: Path) -> list[Document]:
    """Read a PDF from disk and return text chunks."""
    text = extract_pdf_text(path)
    return split_pdf_content(text, source=str(path))
