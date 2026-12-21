"""Orders API — records what the user actually bought and tracks P&L.

Endpoints:
  POST /orders                mark a signal (or bare symbol) as purchased
  GET  /orders                list positions with live unrealized P&L
  POST /orders/{id}/sell      close (or partially close) a position
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_db
from app.data_providers.yfinance_provider import YFinanceProvider
from app.models.stock import Order, Recommendation, Stock
from app.schemas.order import OrderCreate, OrderOut, OrderSell, OrderUpdate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/orders", tags=["Orders"])

_ORDER_DISCLAIMER = (
    "Order tracking records your declared purchases for P&L accounting only. "
    "It does not execute trades and is not investment advice."
)


def _serialize(
    order: Order,
    name: Optional[str],
    rec: Optional[Recommendation],
    current_price: Optional[float],
) -> OrderOut:
    # Fall back to the cached last-known price when no live quote is available
    effective_price = current_price if current_price is not None else order.last_price
    unrealized = None
    unrealized_pct = None
    if order.status == "OPEN" and effective_price is not None:
        unrealized = round((effective_price - order.buy_price) * order.quantity, 2)
        unrealized_pct = round((effective_price / order.buy_price - 1) * 100, 2)
    stop = order.stop_loss if order.stop_loss is not None else (rec.stop_loss if rec else None)
    t1 = order.target1 if order.target1 is not None else (rec.target1 if rec else None)
    t2 = order.target2 if order.target2 is not None else (rec.target2 if rec else None)
    hold = (
        order.suggested_holding_days
        if order.suggested_holding_days is not None
        else (rec.suggested_holding_days if rec else None)
    )
    return OrderOut(
        id=order.id,
        recommendation_id=order.recommendation_id,
        symbol=order.symbol,
        name=name,
        quantity=order.quantity,
        buy_price=order.buy_price,
        bought_at=order.bought_at,
        status=order.status,
        sell_price=order.sell_price,
        sold_at=order.sold_at,
        realized_pnl=order.realized_pnl,
        realized_pnl_pct=order.realized_pnl_pct,
        notes=order.notes,
        current_price=effective_price,
        unrealized_pnl=unrealized,
        unrealized_pnl_pct=unrealized_pct,
        investment_value=round(order.buy_price * order.quantity, 2),
        signal=(rec.signal if rec else None),
        stop_loss=stop,
        target1=t1,
        target2=t2,
        suggested_holding_days=hold,
        exit_note=order.exit_note,
        close_reason=(rec.close_reason if rec else None),
    )


async def _synthesize_exit_plan(symbol: str, buy_price: float, exchange: str = "NSE"):
    """Derive stop/targets for a manually added portfolio stock from real data.

    Uses the same technical pipeline as the scanner (1y OHLCV → features →
    entry/exit engine), then rebases the plan onto the user's actual buy price
    so exit levels sit around their entry, not around today's market price.
    Returns (stop, t1, t2, holding_days, note) or None when data is unavailable.
    """
    from datetime import datetime, timedelta

    import pandas as pd

    from app.ml.features.technical import compute_technical_features
    from app.services.signals.entry_exit_engine import EntryExitEngine

    try:
        end = datetime.utcnow()
        start = end - timedelta(days=365)
        bars = await YFinanceProvider().get_historical_ohlcv(symbol, exchange, start, end, "1d")
        if len(bars) < 60:
            return None
        df = pd.DataFrame([{
            "open": b.open, "high": b.high, "low": b.low,
            "close": b.close, "volume": b.volume,
        } for b in bars])
        df.index = pd.DatetimeIndex([b.timestamp for b in bars])
        df = df.sort_index()
        tech = compute_technical_features(df, nifty_close=None, delivery_pct=None, rs_rank_percentile=50.0)
        plan = EntryExitEngine().compute(tech, "WATCH")
        if not plan.is_valid:
            return None
        # Rebase technical levels onto the user's purchase price
        plan_mid = (plan.entry_low + plan.entry_high) / 2
        offset = buy_price - plan_mid
        stop = max(plan.stop_loss + offset, round(buy_price * 0.90, 2))
        t1 = plan.target1 + offset
        t2 = plan.target2 + offset
        note = (
            f"Synthesized plan: stop ₹{stop:.2f}, partial exit at ₹{t1:.2f}, "
            f"full exit at ₹{t2:.2f}; review within {plan.suggested_holding_days} days."
        )
        return stop, t1, t2, plan.suggested_holding_days, note
    except Exception as e:
        logger.warning(f"Could not synthesize exit plan for {symbol}: {str(e)[:150]}")
        return None


async def _live_prices(symbols: List[str]) -> Dict[str, Optional[float]]:
    """Best-effort live quotes; missing quotes leave P&L fields null."""
    prices: Dict[str, Optional[float]] = {s: None for s in symbols}
    if not symbols:
        return prices
    from app.data_providers.yfinance_provider import YFinanceProvider

    provider = YFinanceProvider()
    semaphore = asyncio.Semaphore(3)   # low concurrency — Yahoo edge limits

    async def fetch(symbol: str) -> None:
        async with semaphore:
            try:
                quote = await provider.get_quote(symbol, "NSE")
                prices[symbol] = quote.ltp
            except Exception as e:
                logger.warning(f"Quote unavailable for {symbol}: {str(e)[:150]}")

    await asyncio.gather(*[fetch(s) for s in symbols])
    return prices


@router.post("", response_model=OrderOut)
async def create_order(
    payload: OrderCreate,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    rec: Optional[Recommendation] = None
    stock: Optional[Stock] = None

    if payload.recommendation_id is not None:
        result = await db.execute(
            select(Recommendation)
            .options(selectinload(Recommendation.stock))
            .where(Recommendation.id == payload.recommendation_id)
        )
        rec = result.scalar_one_or_none()
        if not rec:
            raise HTTPException(status_code=404, detail="Recommendation not found")
        stock = rec.stock
        if payload.symbol and payload.symbol.upper() != stock.symbol.upper():
            raise HTTPException(
                status_code=400,
                detail=f"Symbol {payload.symbol} does not match recommendation ({stock.symbol})",
            )

    if stock is None:
        result = await db.execute(
            select(Stock).where(Stock.symbol == payload.symbol.upper()).limit(1)
        )
        stock = result.scalar_one_or_none()
        if not stock:
            raise HTTPException(status_code=404, detail=f"Unknown NSE symbol: {payload.symbol}")

    plan = None
    if rec is not None:
        exit_note = (
            f"Exit plan: stop ₹{rec.stop_loss}, partial exit at ₹{rec.target1}, "
            f"full exit at ₹{rec.target2}; horizon {rec.suggested_holding_days} days."
        )
        plan = (rec.stop_loss, rec.target1, rec.target2, rec.suggested_holding_days, exit_note)

    order = Order(
        recommendation_id=rec.id if rec else None,
        stock_id=stock.id,
        symbol=stock.symbol,
        quantity=payload.quantity,
        buy_price=payload.buy_price,
        bought_at=payload.bought_at or datetime.utcnow(),
        notes=payload.notes,
        status="OPEN",
        stop_loss=plan[0] if plan else None,
        target1=plan[1] if plan else None,
        target2=plan[2] if plan else None,
        suggested_holding_days=plan[3] if plan else None,
        exit_note=(plan[4] if plan else
                   "Exit plan pending — it is generated shortly after saving; refresh Positions."),
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)

    # Synthesize the exit plan for manual (non-signal) positions in the
    # background so the HTTP response returns promptly even when Yahoo is
    # slow/blocked (plan synthesis retries for ~95s in that case).
    if rec is None:
        order_id = order.id
        symbol = stock.symbol
        buy_price = payload.buy_price

        async def _plan_later() -> None:
            try:
                from app.db.base import AsyncSessionLocal
                async with AsyncSessionLocal() as plan_db:
                    row = (await plan_db.execute(
                        select(Order).where(Order.id == order_id)
                    )).scalar_one_or_none()
                    if row is None or row.stop_loss is not None:
                        return
                    synth = await _synthesize_exit_plan(symbol, buy_price)
                    if synth:
                        (row.stop_loss, row.target1, row.target2,
                         row.suggested_holding_days, row.exit_note) = synth
                    else:
                        row.exit_note = ("No engine plan available — set your own stop "
                                         "discipline and review weekly.")
                    await plan_db.commit()
            except Exception as e:
                logger.warning(f"Background plan synthesis failed for {symbol}: {str(e)[:200]}")

        background_tasks.add_task(_plan_later)

    price = None
    try:
        price = (await _live_prices([stock.symbol]))[stock.symbol]
    except Exception:
        pass
    return _serialize(order, stock.name, rec, price)


@router.get("", response_model=List[OrderOut])
async def list_orders(
    status: Optional[str] = Query(default=None, pattern="^(OPEN|CLOSED)$"),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Order).order_by(Order.bought_at.desc())
    if status:
        stmt = stmt.where(Order.status == status)
    orders = (await db.execute(stmt)).scalars().all()

    rec_ids = {o.recommendation_id for o in orders if o.recommendation_id}
    recs: Dict[int, Recommendation] = {}
    stock_names: Dict[str, str] = {}
    if orders:
        for s in (await db.execute(select(Stock))).scalars():
            stock_names[s.symbol] = s.name
    if rec_ids:
        for r in (await db.execute(select(Recommendation).where(Recommendation.id.in_(rec_ids)))).scalars():
            recs[r.id] = r

    live_syms = sorted({o.symbol for o in orders if o.status == "OPEN"})
    prices = await _live_prices(live_syms)

    return [
        _serialize(
            o,
            stock_names.get(o.symbol, o.symbol),
            recs.get(o.recommendation_id),
            prices.get(o.symbol) if o.status == "OPEN" else None,
        )
        for o in orders
    ]


@router.post("/{order_id}/sell", response_model=List[OrderOut])
async def sell_order(
    order_id: int,
    payload: OrderSell,
    db: AsyncSession = Depends(get_db),
):
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != "OPEN":
        raise HTTPException(status_code=409, detail="Order already closed")

    qty = payload.quantity if payload.quantity is not None else order.quantity
    if qty <= 0 or qty > order.quantity:
        raise HTTPException(
            status_code=400,
            detail=f"Quantity must be between 0 and {order.quantity}",
        )

    price = payload.sell_price
    if price is None:
        try:
            price = (await _live_prices([order.symbol]))[order.symbol]
        except Exception:
            price = None
    if price is None:
        price = order.last_price   # cached from the last successful tracker run
    if price is None:
        raise HTTPException(
            status_code=409,
            detail="Live price unavailable — provide sell_price explicitly",
        )

    now = datetime.utcnow()
    pnl = round((price - order.buy_price) * qty, 2)
    pnl_pct = round((price / order.buy_price - 1) * 100, 2)

    if qty == order.quantity:
        order.status = "CLOSED"
        order.sell_price = price
        order.sold_at = now
        order.realized_pnl = pnl
        order.realized_pnl_pct = pnl_pct
        closed_row = order
        remaining_row = None
    else:
        # Partial exit: close the sold quantity as its own row, keep the rest OPEN
        closed_row = Order(
            recommendation_id=order.recommendation_id,
            stock_id=order.stock_id,
            symbol=order.symbol,
            quantity=qty,
            buy_price=order.buy_price,
            bought_at=order.bought_at,
            status="CLOSED",
            sell_price=price,
            sold_at=now,
            realized_pnl=pnl,
            realized_pnl_pct=pnl_pct,
            notes=order.notes,
        )
        db.add(closed_row)
        order.quantity = round(order.quantity - qty, 6)
        remaining_row = order

    await db.commit()
    for row in (closed_row, remaining_row):
        if row is not None:
            await db.refresh(row)

    out_rows = [r for r in (closed_row, remaining_row) if r is not None]
    names: Dict[str, str] = {}
    for s in (await db.execute(select(Stock))).scalars():
        names[s.symbol] = s.name
    return [
        _serialize(r, names.get(r.symbol, r.symbol), None, None)
        for r in out_rows
    ]


@router.patch("/{order_id}", response_model=OrderOut)
async def update_order(
    order_id: int,
    payload: OrderUpdate,
    db: AsyncSession = Depends(get_db),
):
    """Correct a recorded purchase (quantity, price, or notes)."""
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != "OPEN":
        raise HTTPException(status_code=409, detail="Only open positions can be edited")

    if payload.quantity is not None:
        order.quantity = payload.quantity
    if payload.buy_price is not None:
        order.buy_price = payload.buy_price
    if payload.notes is not None:
        order.notes = payload.notes

    await db.commit()
    await db.refresh(order)

    price = None
    try:
        price = (await _live_prices([order.symbol]))[order.symbol]
    except Exception:
        pass
    names: Dict[str, str] = {}
    for s in (await db.execute(select(Stock))).scalars():
        names[s.symbol] = s.name
    return _serialize(order, names.get(order.symbol, order.symbol), None, price)


@router.delete("/{order_id}")
async def delete_order(
    order_id: int,
    db: AsyncSession = Depends(get_db),
):
    """Remove an order record entirely (open or closed) — e.g. a mistaken entry."""
    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    await db.delete(order)
    await db.commit()
    return {"deleted": order_id, "symbol": order.symbol, "status": order.status}


@router.get("/disclaimer", include_in_schema=False)
async def orders_disclaimer():
    return {"disclaimer": _ORDER_DISCLAIMER}
