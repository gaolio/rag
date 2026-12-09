from fastapi import APIRouter, Depends, HTTPException

from rag_project_test.api.dependencies import get_rag_service
from rag_project_test.models.api import (
    RAGAskRequest,
    RAGAskResponse,
)
from rag_project_test.services.rag import RAGService


router = APIRouter(
    prefix="/api/v1/rag",
    tags=["RAG"],
)


@router.post(
    "/ask",
    response_model=RAGAskResponse,
)
async def ask(
    request: RAGAskRequest,
    service: RAGService = Depends(get_rag_service),
):

    try:
        result = await service.ask(
            question=request.question,
            top_k=request.top_k,
        )

        return result

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="RAG 服务暂时不可用",
        ) from exc
