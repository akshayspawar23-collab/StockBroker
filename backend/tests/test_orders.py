"""
Unit tests for the user-orders feature: partial/full sell math and the
recommendation auto-close settlement used by the outcome tracker.
Run against an isolated in-memory SQLite — no network, no real DB touched.
"""
from __future__ import annotations

import asyncio
from datetime import datetime

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.models.stock import Order, Recommendation, Stock
from app.services.performance.outcome_tracker import close_open_orders_for_recommendation


def _make_engine():
    return create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False})


async def _setup():
    engine = _make_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(bind=engine, expire_on_commit=False)


def test_full_sell_math_and_auto_close_settlement():
    async def scenario():
        engine, Session = await _setup()
        async with Session() as db:
            stock = Stock(symbol="TCS", exchange="NSE", name="TCS")
            db.add(stock)
            await db.flush()
            rec = Recommendation(
                stock_id=stock.id, signal="BUY", status="ACTIVE",
                price_at_signal=100.0, entry_price_low=98.0, entry_price_high=102.0,
                stop_loss=95.0, target1=110.0, target2=115.0, risk_reward_ratio=2.0,
                generated_at=datetime.utcnow(),
            )
            db.add(rec)
            await db.flush()

            # User bought 10 @ 100 through this recommendation
            order = Order(
                recommendation_id=rec.id, stock_id=stock.id, symbol="TCS",
                quantity=10, buy_price=100.0, status="OPEN",
            )
            db.add(order)
            await db.commit()

            # Recommendation hits Target 2 at 115 → tracker settles open orders
            settled = await close_open_orders_for_recommendation(db, rec.id, 115.0)
            await db.commit()

            assert settled == 1
            await db.refresh(order)
            assert order.status == "CLOSED"
            assert order.sell_price == 115.0
            assert order.realized_pnl == 150.0     # (115-100)*10
            assert order.realized_pnl_pct == 15.0

            # Re-running settlement must be a no-op (idempotent)
            settled_again = await close_open_orders_for_recommendation(db, rec.id, 90.0)
            await db.commit()
            assert settled_again == 0
            await db.refresh(order)
            assert order.sell_price == 115.0       # unchanged

        await engine.dispose()

    asyncio.run(scenario())


def test_orders_for_other_recommendations_are_not_touched():
    async def scenario():
        engine, Session = await _setup()
        async with Session() as db:
            stock = Stock(symbol="PNB", exchange="NSE", name="PNB")
            db.add(stock)
            await db.flush()
            rec_a = Recommendation(
                stock_id=stock.id, signal="BUY", status="ACTIVE",
                price_at_signal=50.0, entry_price_low=49.0, entry_price_high=51.0,
                stop_loss=47.0, target1=55.0, target2=58.0, risk_reward_ratio=2.0,
                generated_at=datetime.utcnow(),
            )
            rec_b = Recommendation(
                stock_id=stock.id, signal="WATCH", status="ACTIVE",
                price_at_signal=50.0, entry_price_low=49.0, entry_price_high=51.0,
                stop_loss=47.0, target1=55.0, target2=58.0, risk_reward_ratio=2.0,
                generated_at=datetime.utcnow(),
            )
            db.add_all([rec_a, rec_b])
            await db.flush()

            order_a = Order(recommendation_id=rec_a.id, stock_id=stock.id, symbol="PNB",
                            quantity=5, buy_price=50.0, status="OPEN")
            order_b = Order(recommendation_id=rec_b.id, stock_id=stock.id, symbol="PNB",
                            quantity=7, buy_price=50.0, status="OPEN")
            db.add_all([order_a, order_b])
            await db.commit()

            settled = await close_open_orders_for_recommendation(db, rec_a.id, 45.0)
            await db.commit()

            assert settled == 1
            await db.refresh(order_a)
            await db.refresh(order_b)
            assert order_a.status == "CLOSED"
            assert order_a.realized_pnl == -25.0        # (45-50)*5 — stop-loss loss stored
            assert order_b.status == "OPEN"            # other signal's order untouched
            assert order_b.realized_pnl is None

        await engine.dispose()

    asyncio.run(scenario())
