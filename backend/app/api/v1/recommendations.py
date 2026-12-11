"""Recommendations API endpoints — SQLite-compatible."""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_db
from app.models.stock import Recommendation, Stock, StrategyWeight
from app.schemas.recommendation import (
    RecommendationCard,
    RecommendationDetail,
    TodaysPicks,
    PerformanceSummary,
)

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])

DISCLAIMER = (
    "⚠️ All signals are for educational and informational purposes only. "
    "Market data is delayed ~15 minutes. This is NOT investment advice. "
    "Past performance does not guarantee future results. "
    "Consult a SEBI-registered Research Analyst before investing."
)


def _stock_info(stock):
    return {
        "id": stock.id,
        "symbol": stock.symbol,
        "name": stock.name,
        "exchange": stock.exchange,
        "sector": stock.sector,
    }


def _to_card(rec: Recommendation) -> RecommendationCard:
    from app.schemas.recommendation import StockInfo
    return RecommendationCard(
        id=rec.id,
        stock=StockInfo(**_stock_info(rec.stock)),
        signal=rec.signal,
        status=rec.status,
        current_price=rec.price_at_signal,
        entry_low=rec.entry_price_low,
        entry_high=rec.entry_price_high,
        stop_loss=rec.stop_loss,
        target1=rec.target1,
        target2=rec.target2,
        risk_reward_ratio=rec.risk_reward_ratio,
        suggested_holding_days=rec.suggested_holding_days,
        composite_score=rec.composite_score or 0,
        ai_explanation=rec.ai_explanation,
        data_source=rec.data_source or "DELAYED_15MIN",
        data_timestamp=rec.data_timestamp,
        generated_at=rec.generated_at,
    )


@router.get("/today", response_model=TodaysPicks)
async def get_todays_picks(
    limit: int = Query(default=10, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
):
    today_start = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    result = await db.execute(
        select(Recommendation)
        .join(Recommendation.stock)
        .where(Recommendation.generated_at >= today_start)
        .where(Recommendation.signal.in_(["BUY", "WATCH"]))
        .where(Recommendation.status == "ACTIVE")
        .order_by(desc(Recommendation.composite_score))
        .limit(limit)
    )
    recs = result.scalars().all()
    return TodaysPicks(
        scan_date=datetime.utcnow().strftime("%Y-%m-%d"),
        market_regime="BULL",
        total_scanned=200,
        recommendations=[_to_card(r) for r in recs],
        disclaimer=DISCLAIMER,
    )


@router.get("/active", response_model=List[RecommendationCard])
async def get_active_recommendations(
    signal: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Recommendation)
        .join(Recommendation.stock)
        .where(Recommendation.status == "ACTIVE")
        .order_by(desc(Recommendation.composite_score))
    )
    if signal:
        stmt = stmt.where(Recommendation.signal == signal.upper())
    result = await db.execute(stmt)
    recs = result.scalars().all()
    return [_to_card(r) for r in recs]


@router.get("/performance/summary", response_model=PerformanceSummary)
async def get_performance_summary(db: AsyncSession = Depends(get_db)):
    total_res = await db.execute(select(func.count(Recommendation.id)))
    total = total_res.scalar() or 0

    active_res = await db.execute(
        select(func.count(Recommendation.id)).where(Recommendation.status == "ACTIVE")
    )
    active = active_res.scalar() or 0
    closed = total - active

    closed_res = await db.execute(
        select(Recommendation.realized_pnl_pct)
        .where(Recommendation.realized_pnl_pct.isnot(None))
    )
    pnls = [row[0] for row in closed_res.fetchall()]

    if not pnls:
        return PerformanceSummary(
            total_recommendations=total, active=active, closed=0,
            win_rate_pct=0, avg_profit_pct=0, avg_loss_pct=0,
            expectancy_pct=0, max_drawdown_pct=0,
            best_trade_pct=0, worst_trade_pct=0,
            buy_win_rate=None, watch_win_rate=None,
            strategy_performance=[], bull_win_rate=None, bear_win_rate=None,
            avg_holding_days=None, best_sector=None,
        )

    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    win_rate = len(wins) / len(pnls) * 100
    avg_profit = sum(wins) / len(wins) if wins else 0
    avg_loss = sum(losses) / len(losses) if losses else 0
    expectancy = (win_rate / 100 * avg_profit) + ((1 - win_rate / 100) * avg_loss)

    strat_res = await db.execute(select(StrategyWeight))
    strat_weights = strat_res.scalars().all()
    strategy_performance = [
        {
            "name": sw.strategy_name,
            "win_rate": round((sw.win_rate_90d or 0) * 100, 1),
            "avg_pnl": round(sw.avg_pnl_90d or 0, 2),
            "weight": round(sw.current_weight, 3),
            "total_signals": sw.total_signals or 0,
        }
        for sw in strat_weights
    ]

    holding_res = await db.execute(
        select(func.avg(Recommendation.actual_holding_days))
        .where(Recommendation.actual_holding_days.isnot(None))
    )
    avg_holding = holding_res.scalar()

    return PerformanceSummary(
        total_recommendations=total, active=active, closed=closed,
        win_rate_pct=round(win_rate, 2),
        avg_profit_pct=round(avg_profit, 2),
        avg_loss_pct=round(avg_loss, 2),
        expectancy_pct=round(expectancy, 2),
        max_drawdown_pct=round(min(pnls), 2),
        best_trade_pct=round(max(pnls), 2),
        worst_trade_pct=round(min(pnls), 2),
        buy_win_rate=None, watch_win_rate=None,
        strategy_performance=strategy_performance,
        bull_win_rate=None, bear_win_rate=None,
        avg_holding_days=round(float(avg_holding), 1) if avg_holding else None,
        best_sector=None,
    )


@router.get("/{rec_id}", response_model=RecommendationDetail)
async def get_recommendation_detail(rec_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Recommendation)
        .join(Recommendation.stock)
        .where(Recommendation.id == rec_id)
    )
    rec = result.scalar_one_or_none()
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")

    card = _to_card(rec)
    return RecommendationDetail(
        **card.model_dump(),
        trailing_stop_loss=rec.trailing_stop_loss,
        position_size_pct=rec.position_size_pct,
        risk_per_trade_pct=rec.risk_per_trade_pct,
        signal_strategies=rec.signal_strategies,
        technical_scores=rec.technical_scores,
        fundamental_scores=rec.fundamental_scores,
        institutional_scores=rec.institutional_scores,
        entry_achieved=rec.entry_achieved,
        entry_achieved_at=rec.entry_achieved_at,
        target1_achieved=rec.target1_achieved,
        target2_achieved=rec.target2_achieved,
        stoploss_triggered=rec.stoploss_triggered,
        max_profit_pct=rec.max_profit_pct,
        max_drawdown_pct=rec.max_drawdown_pct,
        realized_pnl_pct=rec.realized_pnl_pct,
        actual_holding_days=rec.actual_holding_days,
        closed_at=rec.closed_at,
        close_reason=rec.close_reason,
    )
