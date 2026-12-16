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

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import get_db
from app.models.stock import Order, Recommendation, Stock
from app.schemas.order import OrderCreate, OrderOut, OrderSell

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
    unrealized = None
    unrealized_pct = None
    if order.status == "OPEN" and current_price is not None:
        unrealized = round((current_price - order.buy_price) * order.quantity, 2)
        unrealized_pct = round((current_price / order.buy_price - 1) * 100, 2)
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
        current_price=current_price,
        unrealized_pnl=unrealized,
        unrealized_pnl_pct=unrealized_pct,
        investment_value=round(order.buy_price * order.quantity, 2),
        signal=(rec.signal if rec else None),
        stop_loss=(rec.stop_loss if rec else None),
        target1=(rec.target1 if rec else None),
        target2=(rec.target2 if rec else None),
        close_reason=(rec.close_reason if rec else None),
    )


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

    order = Order(
        recommendation_id=rec.id if rec else None,
        stock_id=stock.id,
        symbol=stock.symbol,
        quantity=payload.quantity,
        buy_price=payload.buy_price,
        bought_at=payload.bought_at or datetime.utcnow(),
        notes=payload.notes,
        status="OPEN",
    )
    db.add(order)
    await db.commit()
    await db.refresh(order)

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


@router.get("/disclaimer", include_in_schema=False)
async def orders_disclaimer():
    return {"disclaimer": _ORDER_DISCLAIMER}
