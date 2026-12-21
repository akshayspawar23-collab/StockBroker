"""
Self-Learning Performance Engine — Outcome Tracker.

Runs periodically to:
1. Update active recommendations with market outcomes (target hit / stop hit).
2. Record final P&L — NEVER modifies original signal data.
3. Feeds outcomes into strategy weight updater.

Rule: Losing recommendations are NEVER deleted or hidden. They are marked as losses
and factored into strategy performance metrics.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.stock import Order, Recommendation, RecommendationStatus, StrategyOutcome
from app.data_providers.base import MarketDataProvider, DataUnavailableError

logger = logging.getLogger(__name__)


async def close_open_orders_for_recommendation(
    db: AsyncSession, recommendation_id: int, price: float
) -> int:
    """Settle every OPEN user order tied to a recommendation that just closed.

    Marks them CLOSED at `price` and stores realized P&L (₹ and %). Never
    touches already-closed orders. Returns the number of orders settled.
    """
    result = await db.execute(
        select(Order).where(
            Order.recommendation_id == recommendation_id,
            Order.status == "OPEN",
        )
    )
    orders = result.scalars().all()
    now = datetime.utcnow()
    for order in orders:
        order.status = "CLOSED"
        order.sell_price = price
        order.sold_at = now
        order.realized_pnl = round((price - order.buy_price) * order.quantity, 2)
        order.realized_pnl_pct = round((price / order.buy_price - 1) * 100, 2)
        logger.info(
            f"Auto-closed order {order.id} ({order.symbol} x{order.quantity}) "
            f"for rec {recommendation_id} @ {price}: "
            f"P&L {order.realized_pnl} ({order.realized_pnl_pct}%)"
        )
    return len(orders)


class OutcomeTracker:
    """
    Checks all ACTIVE recommendations against current prices and updates outcomes.
    """

    def __init__(self, provider: MarketDataProvider):
        self.provider = provider

    async def run(self, db: AsyncSession) -> dict:
        """
        Main entry point: fetch all active recommendations, check prices, update outcomes.
        Returns a summary dict.
        """
        result = {"checked": 0, "target1_hit": 0, "target2_hit": 0, "stoploss_hit": 0, "expired": 0, "errors": 0}

        # Reconciliation: settle OPEN user orders whose linked recommendation has
        # already closed (e.g. position recorded after the signal expired) so no
        # position is ever left unmanaged.
        try:
            reconciled = await self._reconcile_closed_signal_orders(db)
            if reconciled:
                logger.info(f"OutcomeTracker: reconciled {reconciled} order(s) whose signal already closed")
        except Exception as e:
            logger.warning(f"Order reconciliation failed: {e}", exc_info=True)

        # Cache last-known prices on open orders so the Positions screen always
        # shows P&L, even when later reads cannot fetch a live quote.
        try:
            refreshed = await self._refresh_open_order_prices(db)
            if refreshed:
                logger.info(f"OutcomeTracker: cached prices for {refreshed} open order(s)")
        except Exception as e:
            logger.warning(f"Order price caching failed: {e}", exc_info=True)

        # Load all ACTIVE recommendations
        stmt = (
            select(Recommendation)
            .options(selectinload(Recommendation.stock))
            .where(Recommendation.status == RecommendationStatus.ACTIVE)
        )
        rows = await db.execute(stmt)
        active_recs: List[Recommendation] = rows.scalars().all()

        logger.info(f"OutcomeTracker: checking {len(active_recs)} active recommendations")

        for rec in active_recs:
            try:
                await self._check_recommendation(rec, db)
                result["checked"] += 1
            except DataUnavailableError as e:
                logger.warning(f"Price unavailable for rec {rec.id}: {e}")
                result["errors"] += 1
            except Exception as e:
                logger.error(f"Unexpected error tracking rec {rec.id}: {e}", exc_info=True)
                result["errors"] += 1

        await db.commit()

        # After all updates, trigger strategy weight recalculation
        await self._update_strategy_attribution(db)

        return result

    async def _refresh_open_order_prices(self, db: AsyncSession) -> int:
        """Store each open order's latest market price (best-effort per symbol)."""
        orders = (await db.execute(
            select(Order).where(Order.status == "OPEN")
        )).scalars().all()
        now = datetime.utcnow()
        updated = 0
        for order in orders:
            try:
                quote = await self.provider.get_quote(order.symbol, "NSE")
                order.last_price = quote.ltp
                order.last_price_at = now
                updated += 1
            except Exception:
                continue
        if updated:
            await db.commit()
        return updated

    async def _reconcile_closed_signal_orders(self, db: AsyncSession) -> int:
        """Close OPEN orders tied to recommendations that are no longer active."""
        closed_statuses = [
            RecommendationStatus.TARGET1_HIT,
            RecommendationStatus.TARGET2_HIT,
            RecommendationStatus.STOPLOSS_HIT,
            RecommendationStatus.EXPIRED,
            RecommendationStatus.MANUAL_EXIT,
        ]
        rows = (await db.execute(
            select(Order, Recommendation)
            .join(Recommendation, Recommendation.id == Order.recommendation_id)
            .where(Order.status == "OPEN")
            .where(Recommendation.status.in_(closed_statuses))
        )).all()
        settled = 0
        for order, rec in rows:
            price = rec.close_price or rec.price_at_signal
            order.status = "CLOSED"
            order.sell_price = price
            order.sold_at = rec.closed_at or datetime.utcnow()
            order.realized_pnl = round((price - order.buy_price) * order.quantity, 2)
            order.realized_pnl_pct = round((price / order.buy_price - 1) * 100, 2)
            order.notes = (order.notes or "") + " | settled on signal close"
            settled += 1
        if settled:
            await db.commit()
        return settled

    async def _check_recommendation(self, rec: Recommendation, db: AsyncSession) -> None:
        """
        Check a single recommendation against current price and update outcome fields.
        Original signal fields (generated_at, entry, stop, targets) are NEVER touched.
        """
        stock = rec.stock

        # Get current price
        quote = await self.provider.get_quote(stock.symbol, stock.exchange)
        current_price = quote.ltp
        now = datetime.utcnow()

        # Track max profit and drawdown from entry
        if rec.entry_achieved:
            entry = rec.entry_achieved_price or rec.entry_price_low
            pnl_pct = (current_price - entry) / (entry + 1e-10) * 100

            # Update max profit
            if rec.max_profit_pct is None or pnl_pct > rec.max_profit_pct:
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(max_profit_pct=round(pnl_pct, 4))
                )

            # Update max drawdown (most negative P&L seen)
            if pnl_pct < 0 and (rec.max_drawdown_pct is None or pnl_pct < rec.max_drawdown_pct):
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(max_drawdown_pct=round(pnl_pct, 4))
                )

        # ── Check if entry was achieved ──────────────────────────────────────
        if not rec.entry_achieved:
            if rec.entry_price_low <= current_price <= rec.entry_price_high:
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(
                        entry_achieved=True,
                        entry_achieved_at=now,
                        entry_achieved_price=current_price,
                    )
                )
                logger.info(f"Entry achieved for rec {rec.id} ({stock.symbol}) @ {current_price}")

        # ── Check target / stop ──────────────────────────────────────────────
        if rec.entry_achieved:
            entry = rec.entry_achieved_price or rec.entry_price_low

            # Stop-loss check (priority over target)
            if current_price <= rec.stop_loss and not rec.stoploss_triggered:
                realized_pnl = (current_price - entry) / (entry + 1e-10) * 100
                holding_days = (now - rec.entry_achieved_at).days if rec.entry_achieved_at else None
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(
                        stoploss_triggered=True,
                        stoploss_triggered_at=now,
                        status=RecommendationStatus.STOPLOSS_HIT,
                        realized_pnl_pct=round(realized_pnl, 4),
                        close_price=current_price,
                        closed_at=now,
                        close_reason="STOPLOSS",
                        actual_holding_days=holding_days,
                    )
                )
                await close_open_orders_for_recommendation(db, rec.id, current_price)
                logger.info(f"Stop-loss triggered for rec {rec.id} ({stock.symbol}): P&L {realized_pnl:.2f}%")

            # Target 2 check
            elif current_price >= rec.target2 and not rec.target2_achieved:
                realized_pnl = (current_price - entry) / (entry + 1e-10) * 100
                holding_days = (now - rec.entry_achieved_at).days if rec.entry_achieved_at else None
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(
                        target2_achieved=True,
                        target2_achieved_at=now,
                        target1_achieved=True,
                        status=RecommendationStatus.TARGET2_HIT,
                        realized_pnl_pct=round(realized_pnl, 4),
                        close_price=current_price,
                        closed_at=now,
                        close_reason="TARGET2",
                        actual_holding_days=holding_days,
                    )
                )
                await close_open_orders_for_recommendation(db, rec.id, current_price)
                logger.info(f"Target 2 hit for rec {rec.id} ({stock.symbol}): P&L {realized_pnl:.2f}%")

            # Target 1 check
            elif current_price >= rec.target1 and not rec.target1_achieved:
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(
                        target1_achieved=True,
                        target1_achieved_at=now,
                        status=RecommendationStatus.TARGET1_HIT,
                    )
                )
                logger.info(f"Target 1 hit for rec {rec.id} ({stock.symbol}) @ {current_price}")

        # ── Expiry check ─────────────────────────────────────────────────────
        if rec.suggested_holding_days:
            age_days = (now - rec.generated_at).days
            max_age = rec.suggested_holding_days * 2  # allow 2x holding period
            if age_days > max_age and rec.status == RecommendationStatus.ACTIVE:
                entry = rec.entry_achieved_price or rec.entry_price_low or rec.price_at_signal
                realized_pnl = (current_price - entry) / (entry + 1e-10) * 100 if entry else 0
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(
                        status=RecommendationStatus.EXPIRED,
                        realized_pnl_pct=round(realized_pnl, 4),
                        close_price=current_price,
                        closed_at=now,
                        close_reason="EXPIRED",
                        actual_holding_days=age_days,
                    )
                )
                await close_open_orders_for_recommendation(db, rec.id, current_price)
                logger.info(f"Recommendation {rec.id} expired after {age_days} days")

    async def _update_strategy_attribution(self, db: AsyncSession) -> None:
        """
        For newly closed recommendations, create StrategyOutcome records
        and trigger strategy weight updates.
        """
        from app.models.stock import StrategyWeight

        # Find recently closed recs without strategy outcomes
        stmt = (
            select(Recommendation)
            .where(
                Recommendation.status.in_([
                    RecommendationStatus.TARGET1_HIT,
                    RecommendationStatus.TARGET2_HIT,
                    RecommendationStatus.STOPLOSS_HIT,
                    RecommendationStatus.EXPIRED,
                ])
            )
            .where(Recommendation.realized_pnl_pct.isnot(None))
        )
        result = await db.execute(stmt)
        closed_recs: List[Recommendation] = result.scalars().all()

        for rec in closed_recs:
            # Check if outcomes already recorded
            existing = await db.execute(
                select(StrategyOutcome).where(StrategyOutcome.recommendation_id == rec.id).limit(1)
            )
            if existing.scalar_one_or_none():
                continue  # already processed

            if not rec.signal_strategies:
                continue

            pnl = rec.realized_pnl_pct or 0
            is_win = pnl > 0

            for strategy_name, strategy_score in rec.signal_strategies.items():
                outcome = StrategyOutcome(
                    recommendation_id=rec.id,
                    strategy_name=strategy_name,
                    strategy_score=strategy_score,
                    weight_at_signal=1.0,  # default; will be replaced with actual weight
                    signal_contributed=rec.signal,
                    outcome_pnl_pct=pnl,
                    outcome_correct=is_win,
                )
                db.add(outcome)

        await db.commit()
