"""Backfill exit plans for open orders that have none.

Positions added from the app while Railway's Yahoo egress is blocked get no
synthesized stop/targets (the plan fields stay NULL). This script runs from a
machine whose IP Yahoo serves normally, generates the plan with the same
engine the app uses, and writes it into production Postgres.

Usage (from backend/):
    .venv/bin/python scripts/plan_orders.py
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CRED_FILE = Path.home() / ".config" / "stockbroker" / "prod_db.url"


async def main() -> None:
    os.environ["DATABASE_URL"] = CRED_FILE.read_text().strip()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    logging.getLogger("yfinance").setLevel(logging.WARNING)

    from sqlalchemy import select

    from app.db.base import AsyncSessionLocal
    from app.models.stock import Order
    from app.api.v1.orders import _synthesize_exit_plan

    async with AsyncSessionLocal() as db:
        orders = (await db.execute(
            select(Order).where(Order.status == "OPEN")
        )).scalars().all()
        planned = 0
        for order in orders:
            if order.stop_loss is not None:
                continue
            plan = await _synthesize_exit_plan(order.symbol, order.buy_price)
            if plan:
                order.stop_loss, order.target1, order.target2, order.suggested_holding_days, order.exit_note = plan
                planned += 1
                print(f"planned {order.symbol}: stop {plan[0]} T1 {plan[1]} T2 {plan[2]} hold {plan[3]}d")
            else:
                order.exit_note = "No engine plan available — set your own stop discipline and review weekly."
                print(f"no plan possible for {order.symbol} (data unavailable)")
        await db.commit()
        print(f"done — plans written: {planned}")


if __name__ == "__main__":
    asyncio.run(main())
