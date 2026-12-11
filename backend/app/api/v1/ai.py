"""
AI Intelligence API endpoint.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_db
from app.schemas.recommendation import AIQueryRequest, AIQueryResponse
from app.services.ai_intelligence import AIIntelligenceService
from app.data_providers.yfinance_provider import YFinanceProvider

router = APIRouter(prefix="/ai", tags=["AI Intelligence"])


def get_ai_service() -> AIIntelligenceService:
    return AIIntelligenceService(provider=YFinanceProvider())


@router.post("/ask", response_model=AIQueryResponse)
async def ask_ai(
    request: AIQueryRequest,
    service: AIIntelligenceService = Depends(get_ai_service),
):
    """
    Ask the AI about any stock or market condition.
    Answers are grounded in real (delayed) market data.
    """
    result = await service.answer(
        question=request.question,
        context_symbols=request.symbols or [],
    )
    return AIQueryResponse(**result)
