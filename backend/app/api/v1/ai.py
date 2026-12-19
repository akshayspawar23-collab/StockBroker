"""
AI Intelligence API endpoint.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.base import get_db
from app.schemas.recommendation import AIQueryRequest, AIQueryResponse
from app.services.ai_intelligence import AIIntelligenceService
from app.data_providers.yfinance_provider import YFinanceProvider

router = APIRouter(prefix="/ai", tags=["AI Intelligence"])

logger = logging.getLogger(__name__)


def get_ai_service() -> AIIntelligenceService:
    return AIIntelligenceService(provider=YFinanceProvider())


@router.post("/ask", response_model=AIQueryResponse)
async def ask_ai(
    request: AIQueryRequest,
    service: AIIntelligenceService = Depends(get_ai_service),
    db: AsyncSession = Depends(get_db),
):
    """
    Ask the AI about any stock or market condition.
    Uses the LLM when OPENAI_API_KEY is configured; otherwise answers from
    the app's own database (signals, positions, performance) so the chat
    never returns a dead-end "configure a key" message.
    """
    if getattr(service, "client", None):
        try:
            result = await service.answer(
                question=request.question,
                context_symbols=request.symbols or [],
            )
            return AIQueryResponse(**result)
        except Exception as e:
            logger.warning(f"LLM path failed, using database fallback: {e}")

    result = await database_answer(db, request.question, request.symbols or [])
    return AIQueryResponse(**result)


async def database_answer(db: AsyncSession, question: str, symbols: list[str]) -> dict:
    """Grounded fallback answers built from live app data — no LLM required."""
    from datetime import datetime, timedelta

    from sqlalchemy import func

    from app.models.stock import MarketCondition, Order, Recommendation, Stock

    q = (question or "").lower()
    now = datetime.utcnow()

    # Market regime snapshot
    cond = (await db.execute(
        select(MarketCondition).order_by(MarketCondition.date.desc()).limit(1)
    )).scalar_one_or_none()

    # Top active signals
    recs = (await db.execute(
        select(Recommendation)
        .options(selectinload(Recommendation.stock))
        .where(Recommendation.status == "ACTIVE")
        .order_by(Recommendation.composite_score.desc())
        .limit(5)
    )).scalars().all()

    # Open user positions with exit plans
    open_orders = (await db.execute(
        select(Order).where(Order.status == "OPEN")
    )).scalars().all()

    def _fmt_rec(r: Recommendation) -> str:
        return (f"{r.stock.symbol} ({r.signal}, score {r.composite_score:.0f}) "
                f"entry ₹{r.entry_price_low}–₹{r.entry_price_high}, stop ₹{r.stop_loss}, "
                f"targets ₹{r.target1}/₹{r.target2}")

    def _fmt_order(o: Order) -> str:
        plan = ""
        if o.stop_loss:
            plan = (f" — exit plan: stop ₹{o.stop_loss}, partial ₹{o.target1}, "
                    f"full ₹{o.target2}")
        return f"{o.symbol} x{o.quantity:g} @ ₹{o.buy_price}{plan}"

    lines: list[str] = []

    asked_symbols = {s.upper() for s in symbols if s}

    if any(k in q for k in ("exit", "sell", "stop loss", "stop-loss")) or open_orders and "position" in q:
        if open_orders:
            lines.append("Your open positions and their exit plans:")
            lines.extend(f"• { _fmt_order(o) }" for o in open_orders)
            lines.append("Rules: exit fully if price touches the stop; take partial profit at Target 1; close the rest at Target 2 or when the horizon elapses.")
        else:
            lines.append("You have no open positions yet. Mark a signal as Bought (or add a stock in Positions) and its exit plan will appear here.")

    elif asked_symbols or any(k in q for k in ("pick", "buy", "signal", "top", "recommend")):
        if recs:
            lines.append("Current top signals (delayed data):")
            lines.extend(f"• {_fmt_rec(r)}" for r in recs[:5])
        else:
            lines.append("No active signals right now — run a scan during market hours and ask again.")

    elif any(k in q for k in ("performance", "win rate", "stats", "p&l", "pnl", "profit")):
        total = (await db.execute(select(func.count(Recommendation.id)))).scalar() or 0
        active = (await db.execute(
            select(func.count(Recommendation.id)).where(Recommendation.status == "ACTIVE")
        )).scalar() or 0
        closed_recs = total - active
        closed_orders = (await db.execute(
            select(func.count(Order.id)).where(Order.status == "CLOSED")
        )).scalar() or 0
        realized = (await db.execute(
            select(func.coalesce(func.sum(Order.realized_pnl), 0.0))
        )).scalar() or 0.0
        wins = (await db.execute(
            select(func.count(Order.id))
            .where(Order.status == "CLOSED")
            .where(Order.realized_pnl > 0)
        )).scalar() or 0
        lines.append(
            f"Signals: {total} total, {active} active, {closed_recs} closed by the engine. "
            f"Your closed positions: {closed_orders}, realized P&L ₹{realized:.2f}"
            + (f", win rate on your trades {(wins / closed_orders * 100):.0f}%" if closed_orders else "")
            + "."
        )

    elif any(k in q for k in ("trend", "market", "regime", "nifty")):
        regime = cond.regime if cond else "unavailable"
        nifty = f"₹{cond.nifty_close:.0f}" if cond and cond.nifty_close else "n/a"
        chg = f"{cond.nifty_change_pct:+.2f}%" if cond and cond.nifty_change_pct is not None else "n/a"
        lines.append(f"Latest scan regime: {regime}; Nifty 50 {nifty} ({chg} on its last session). Signals are re-generated each market scan.")

    else:
        overview = [f"Market regime (last scan): {cond.regime if cond else 'n/a'}."]
        if recs:
            overview.append(f"Top signal right now: {_fmt_rec(recs[0])}")
        if open_orders:
            overview.append(f"You hold {len(open_orders)} open position(s); ask 'what are my exit plans' for details.")
        lines.append(" ".join(overview))

    # Symbol-specific plan when the user names one
    for sym in asked_symbols:
        rec = next((r for r in recs if r.stock.symbol.upper() == sym), None)
        if rec:
            lines.append(f"Plan for {sym}: {_fmt_rec(rec)}")
        else:
            stock = (await db.execute(
                select(Stock).where(Stock.symbol == sym).limit(1)
            )).scalar_one_or_none()
            lines.append(
                f"{sym}: no active signal" + (" (symbol is in the scanned universe)." if stock else " (not in the scanned universe).")
            )

    return {
        "answer": "\n".join(lines),
        "data_sources": ["App database (signals & positions)", "Yahoo Finance (15-min delayed)"],
        "data_timestamp": now.isoformat(),
        "disclaimer": "Educational purposes only. Not investment advice. Consult a SEBI-registered Research Analyst.",
        "data_delay": "15 minutes",
    }

