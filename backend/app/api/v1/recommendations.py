"""Recommendations API endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Optional

import logging

import pytz
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select, desc
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.base import get_db
from app.models.stock import (
    MarketCondition,
    Order,
    Recommendation,
    RecommendationStatus,
    Stock,
    StrategyWeight,
)
from app.schemas.recommendation import (
    RecommendationCard,
    RecommendationDetail,
    TodaysPicks,
    PerformanceSummary,
)

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])

logger = logging.getLogger(__name__)

# In-memory throttle for on-demand scan triggers (per process)
_last_auto_scan_attempt: Optional[datetime] = None

DISCLAIMER = (
    "⚠️ All signals are for educational and informational purposes only. "
    "Market data is delayed ~15 minutes. This is NOT investment advice. "
    "Past performance does not guarantee future results. "
    "Consult a SEBI-registered Research Analyst before investing."
)

IST = pytz.timezone("Asia/Kolkata")

NSE_MARKET_OPEN = (9, 15)
NSE_MARKET_CLOSE = (15, 30)


def _nse_holidays() -> set:
    """NSE trading holidays, overridable via NSE_HOLIDAYS env (comma-separated YYYY-MM-DD)."""
    raw = settings.NSE_HOLIDAYS or ""
    return {d.strip() for d in raw.split(",") if d.strip()}


def _last_trading_day_start() -> datetime:
    """
    Return UTC datetime for the start of the most recent trading day
    (skips weekends, goes back up to 7 days).
    NSE trading day = Mon–Fri.
    """
    ist_now = datetime.now(IST)
    day = ist_now.date()

    for _ in range(7):
        # Weekday 0=Mon … 4=Fri, 5=Sat, 6=Sun
        if day.weekday() < 5:
            # Convert IST midnight to UTC
            ist_midnight = IST.localize(datetime(day.year, day.month, day.day, 0, 0, 0))
            return ist_midnight.astimezone(pytz.utc).replace(tzinfo=None)
        day -= timedelta(days=1)

    # Fallback: 7 days ago
    return datetime.utcnow() - timedelta(days=7)


def _market_status() -> dict:
    """
    Returns current NSE market status and a human-readable label.

    Session: Mon–Fri 09:15–15:30 IST, excluding NSE trading holidays.
    """
    now_ist = datetime.now(IST)
    weekday = now_ist.weekday()   # 0=Mon, 6=Sun
    today_iso = now_ist.strftime("%Y-%m-%d")
    is_trading_day = weekday < 5 and today_iso not in _nse_holidays()

    clock = (now_ist.hour, now_ist.minute)
    after_open = clock >= NSE_MARKET_OPEN
    before_close = clock <= NSE_MARKET_CLOSE
    is_open = is_trading_day and after_open and before_close

    if is_open:
        label = "Market Open"
        state = "OPEN"
    elif is_trading_day and not after_open:
        label = "Pre-market — NSE opens at 9:15 AM IST today"
        state = "PRE_MARKET"
    elif is_trading_day and not before_close:
        label = "Market Closed — opens 9:15 AM IST tomorrow"
        state = "CLOSED"
    elif weekday == 4:   # Friday after close
        label = "Market Closed — opens Monday 9:15 AM IST"
        state = "CLOSED"
    elif weekday == 5:    # Saturday
        label = "Market Closed — opens Monday 9:15 AM IST"
        state = "CLOSED"
    else:                 # Sunday or holiday
        label = "Market Closed — opens next trading day 9:15 AM IST"
        state = "CLOSED"

    return {"is_open": is_open, "state": state, "label": label}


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
    background_tasks: BackgroundTasks,
    limit: int = Query(default=10, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
):
    status = _market_status()
    last_trading_start = _last_trading_day_start()

    # Real universe size — no hardcoded counts
    universe_res = await db.execute(
        select(func.count(Stock.id)).where(Stock.is_active == True)
    )
    total_scanned = universe_res.scalar() or 0

    # Real regime from the latest scan snapshot (fallback: SIDEWAYS)
    regime_res = await db.execute(
        select(MarketCondition).order_by(desc(MarketCondition.date)).limit(1)
    )
    latest_condition = regime_res.scalar_one_or_none()
    market_regime = (latest_condition.regime if latest_condition else None) or "SIDEWAYS"

    # Show every recommendation the engine currently stands behind: signals from
    # the latest scan first, then still-ACTIVE signals from earlier sessions
    # (within 30 days) so consistent picks never silently vanish from the list.
    result = await db.execute(
        select(Recommendation)
        .options(selectinload(Recommendation.stock))
        .join(Recommendation.stock)
        .where(Recommendation.generated_at >= datetime.utcnow() - timedelta(days=30))
        .where(Recommendation.signal.in_(["BUY", "WATCH"]))
        .where(Recommendation.status == "ACTIVE")
        .order_by(desc(Recommendation.generated_at))
        .limit(40)
    )
    recs = result.scalars().all()
    # Fresh-session signals first, then by composite score within each bucket
    recs = sorted(
        recs,
        key=lambda r: (
            r.generated_at >= last_trading_start,
            r.composite_score or 0,
        ),
        reverse=True,
    )[:limit]

    # Build scan_date label
    ist_today = datetime.now(IST).strftime("%Y-%m-%d")
    scan_label = ist_today

    # Most recent signal timestamp — tells the user how fresh the data is
    last_scan_res = await db.execute(
        select(func.max(Recommendation.generated_at))
    )
    last_scan_at = last_scan_res.scalar()

    # ── Automatic data refresh ────────────────────────────────────────────────
    # If the market is open (or just about to open) and the last successful
    # scan is older than 30 minutes, kick a background scan so the app's data
    # stays timely without anyone pressing a button. Throttled to one attempt
    # per 15 minutes per process; failures (e.g. Yahoo edge limits on Railway)
    # are logged by the scanner and leave current data untouched.
    global _last_auto_scan_attempt
    scan_is_stale = (
        last_scan_at is None
        or (datetime.utcnow() - last_scan_at).total_seconds() > 30 * 60
    )
    auto_scan_allowed = (
        _last_auto_scan_attempt is None
        or (datetime.utcnow() - _last_auto_scan_attempt).total_seconds() > 15 * 60
    )
    if (status["is_open"] or status["state"] == "PRE_MARKET") and scan_is_stale and auto_scan_allowed:
        _last_auto_scan_attempt = datetime.utcnow()

        async def _auto_scan() -> None:
            try:
                from app.db.base import AsyncSessionLocal
                from app.data_providers.yfinance_provider import YFinanceProvider
                from app.services.scanner import MarketScanner
                async with AsyncSessionLocal() as scan_db:
                    ids = await MarketScanner(provider=YFinanceProvider()).run_full_scan(scan_db)
                logger.info(f"Auto-refresh scan completed: {len(ids)} recommendations")
            except Exception as e:
                logger.warning(f"Auto-refresh scan failed: {str(e)[:200]}")

        background_tasks.add_task(_auto_scan)

    # Build disclaimer with market status
    if status["state"] == "OPEN":
        note = "🟢 " + status["label"]
    elif status["state"] == "PRE_MARKET":
        note = "🟠 " + status["label"]
    else:
        note = f"🔴 {status['label']}"
        if recs:
            # Show what date those signals are from
            oldest = min(r.generated_at for r in recs)
            sig_date_ist = pytz.utc.localize(oldest).astimezone(IST).strftime("%d %b %Y")
            note += (
                f"\n📋 Includes signals the engine still stands behind, back to {sig_date_ist}. "
                "Each card shows its own recommended-since date."
            )

    full_disclaimer = DISCLAIMER + f"\n\n{note}"

    return TodaysPicks(
        scan_date=scan_label,
        market_regime=market_regime,
        total_scanned=total_scanned,
        market_open=status["is_open"],
        market_state=status["state"],
        market_status_label=status["label"],
        last_scan_at=last_scan_at,
        recommendations=[_to_card(r) for r in recs],
        disclaimer=full_disclaimer,
    )


@router.get("/active", response_model=List[RecommendationCard])
async def get_active_recommendations(
    signal: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(Recommendation)
        .options(selectinload(Recommendation.stock))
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

    closed_res = await db.execute(
        select(Recommendation.realized_pnl_pct)
        .where(Recommendation.realized_pnl_pct.isnot(None))
    )
    rec_pnls = [row[0] for row in closed_res.fetchall()]

    # ── Portfolio (user orders) aggregates ────────────────────────────────────
    # Blended into win-rate/expectancy so performance reflects real trades,
    # not only engine-simulated recommendation outcomes.
    open_orders = (await db.execute(
        select(Order).where(Order.status == "OPEN")
    )).scalars().all()
    closed_orders = (await db.execute(
        select(Order).where(Order.status == "CLOSED")
    )).scalars().all()
    order_pnl_pcts = [o.realized_pnl_pct for o in closed_orders if o.realized_pnl_pct is not None]

    unrealized_total = None
    try:
        from app.api.v1.orders import _live_prices
        if open_orders:
            prices = await _live_prices(sorted({o.symbol for o in open_orders}))
            unrealized_total = round(sum(
                (prices[o.symbol] - o.buy_price) * o.quantity
                for o in open_orders if prices.get(o.symbol) is not None
            ), 2)
    except Exception:
        unrealized_total = None

    orders_realized = round(sum(o.realized_pnl or 0 for o in closed_orders), 2)
    invested = round(sum(o.buy_price * o.quantity for o in open_orders), 2)

    pnls = rec_pnls + order_pnl_pcts

    def _portfolio_fields(**kwargs):
        return dict(
            orders_open=len(open_orders),
            orders_closed=len(closed_orders),
            orders_realized_pnl=orders_realized,
            orders_unrealized_pnl=unrealized_total,
            orders_invested_value=invested,
            as_of=datetime.utcnow(),
            **kwargs,
        )

    if not pnls:
        return PerformanceSummary(
            total_recommendations=total, active=active, closed=closed,
            win_rate_pct=0, avg_profit_pct=0, avg_loss_pct=0,
            expectancy_pct=0, max_drawdown_pct=0,
            best_trade_pct=0, worst_trade_pct=0,
            buy_win_rate=None, watch_win_rate=None,
            strategy_performance=strategy_performance,
            bull_win_rate=None, bear_win_rate=None,
            avg_holding_days=None, best_sector=None,
            **_portfolio_fields(),
        )

    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    win_rate = len(wins) / len(pnls) * 100
    avg_profit = sum(wins) / len(wins) if wins else 0
    avg_loss = sum(losses) / len(losses) if losses else 0
    expectancy = (win_rate / 100 * avg_profit) + ((1 - win_rate / 100) * avg_loss)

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
        worst_trade_pct=round(min(pnls), 2),        buy_win_rate=None, watch_win_rate=None,
        strategy_performance=strategy_performance,
        bull_win_rate=None, bear_win_rate=None,
        avg_holding_days=round(float(avg_holding), 1) if avg_holding else None,
        best_sector=None,
        **_portfolio_fields(),
    )


@router.get("/history/{symbol}")
async def get_signal_history(symbol: str, db: AsyncSession = Depends(get_db)):
    """
    Signal history and consistency for one stock: how long and how strongly the
    engine has been recommending it, every past signal with its outcome, and
    the current stance. Lets a user judge whether a stock is consistently
    recommended before buying.
    """
    sym = symbol.upper().strip()
    stock_res = await db.execute(
        select(Stock).where(Stock.symbol == sym).limit(1)
    )
    stock = stock_res.scalar_one_or_none()
    if not stock:
        raise HTTPException(status_code=404, detail=f"Unknown NSE symbol: {symbol}")

    rows = (await db.execute(
        select(Recommendation)
        .where(Recommendation.stock_id == stock.id)
        .order_by(desc(Recommendation.generated_at))
        .limit(25)
    )).scalars().all()

    now = datetime.utcnow()
    active = [r for r in rows if r.status == RecommendationStatus.ACTIVE.value]
    recent_30d = [r for r in rows if (now - r.generated_at).days <= 30]
    scores = [r.composite_score or 0 for r in recent_30d]

    stance = "No active signal"
    tenure_days = None
    if active:
        stance = f"{active[0].signal} — active"
        tenure_days = (now - min(r.generated_at for r in active)).days

    history = [
        {
            "signal": r.signal,
            "score": r.composite_score,
            "generated_at": r.generated_at,
            "status": r.status,
            "close_reason": r.close_reason,
            "realized_pnl_pct": r.realized_pnl_pct,
        }
        for r in rows
    ]

    return {
        "symbol": stock.symbol,
        "name": stock.name,
        "sector": stock.sector,
        "current_stance": stance,
        "active_since_days": tenure_days,
        "signals_last_30d": len(recent_30d),
        "buy_signals_last_30d": sum(1 for r in recent_30d if r.signal == "BUY"),
        "watch_signals_last_30d": sum(1 for r in recent_30d if r.signal == "WATCH"),
        "avg_score_30d": round(sum(scores) / len(scores), 1) if scores else None,
        "latest_score": rows[0].composite_score if rows else None,
        "history": history,
    }


@router.get("/{rec_id}", response_model=RecommendationDetail)
async def get_recommendation_detail(rec_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Recommendation)
        .options(selectinload(Recommendation.stock))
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
