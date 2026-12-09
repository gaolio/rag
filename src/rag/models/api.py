from pydantic import BaseModel, Field


class RagAskRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=2000,
        description="The question to ask the RAG model",
    )
    knowledge_base_id: str | None

    top_k: int = Field(
        ...,
        ge=1,
        le=20,
        description="The number of results to return",
    )


# RAG Response
class SourceResponse(BaseModel):
    citation_id: str
    chunk_id: str
    document_id: str
    content: str
    metadata: dict


# RAG Response
class RagAskResponse(BaseModel):
    sources: list[SourceResponse]
    answer: str
    question: str
