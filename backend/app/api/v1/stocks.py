"""
Stocks API — search, quote, and universe management.
"""
from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel

from app.db.base import get_db
from app.data_providers.yfinance_provider import YFinanceProvider
from app.models.stock import Stock, Exchange

router = APIRouter(prefix="/stocks", tags=["Stocks"])


class QuoteResponse(BaseModel):
    symbol: str
    name: str
    exchange: str
    ltp: float
    open: float
    high: float
    low: float
    prev_close: float
    change_pct: float
    volume: int
    is_delayed: bool
    data_source: str
    timestamp: str
    delay_warning: str = "Data is delayed ~15 minutes. Verify current price before trading."


class StockSearchResult(BaseModel):
    id: int
    symbol: str
    name: str
    exchange: str
    sector: Optional[str]

    model_config = {"from_attributes": True}


@router.get("/search", response_model=List[StockSearchResult])
async def search_stocks(
    q: str = Query(..., min_length=1, max_length=50),
    db: AsyncSession = Depends(get_db),
):
    """Search stocks by symbol or name."""
    result = await db.execute(
        select(Stock)
        .where(
            or_(
                Stock.symbol.ilike(f"%{q.upper()}%"),
                Stock.name.ilike(f"%{q}%"),
            )
        )
        .limit(20)
    )
    return result.scalars().all()


@router.get("/{symbol}/quote", response_model=QuoteResponse)
async def get_quote(symbol: str, exchange: str = Query(default="NSE")):
    """
    Get the latest quote for a stock.
    Data is delayed ~15 minutes from Yahoo Finance.
    """
    provider = YFinanceProvider()
    try:
        quote = await provider.get_quote(symbol.upper(), exchange.upper())
        change_pct = (quote.ltp - quote.prev_close) / (quote.prev_close + 1e-10) * 100
        return QuoteResponse(
            symbol=quote.symbol,
            name=symbol.upper(),
            exchange=quote.exchange,
            ltp=round(quote.ltp, 2),
            open=round(quote.open, 2),
            high=round(quote.high, 2),
            low=round(quote.low, 2),
            prev_close=round(quote.prev_close, 2),
            change_pct=round(change_pct, 2),
            volume=quote.volume,
            is_delayed=quote.is_delayed,
            data_source=quote.data_source,
            timestamp=quote.timestamp.isoformat(),
        )
    except Exception as e:
        raise HTTPException(status_code=404, detail=f"Quote unavailable for {symbol}: {str(e)}")
