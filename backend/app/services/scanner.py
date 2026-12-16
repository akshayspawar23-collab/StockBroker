"""
Market Scanner — the main orchestrator.

Runs the full recommendation pipeline:
1. Loads active stock universe
2. Fetches OHLCV + fundamentals for each stock
3. Computes technical features
4. Scores via composite strategy scorer
5. Computes entry/exit plans
6. Filters by minimum quality threshold
7. Saves recommendations to DB (original signal locked immediately)
8. Triggers AI explanation generation
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
import pytz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.data_providers.base import MarketDataProvider, DataUnavailableError
from app.db.base import AsyncSessionLocal
from app.ml.features.technical import compute_technical_features, TechnicalFeatures
from app.models.stock import (
    MarketCondition,
    Recommendation,
    RecommendationStatus,
    SignalType,
    Stock,
    StrategyWeight,
    DataSourceType,
    Exchange,
)
from app.services.signals.strategy_scorer import CompositeScorer
from app.services.signals.entry_exit_engine import EntryExitEngine, EntryExitPlan

logger = logging.getLogger(__name__)

IST = pytz.timezone("Asia/Kolkata")


class MarketScanner:
    """
    Full-universe scanner that generates today's recommendations.
    """

    def __init__(self, provider: MarketDataProvider):
        self.provider = provider
        self.engine = EntryExitEngine()
        # Per-scan OHLCV cache: one download per symbol, reused by the RS pass
        # and the per-stock pipeline (halves Yahoo request volume per scan).
        self._bars_cache: Dict[Tuple[str, str, str, str], List] = {}
        self._consecutive_failures = 0
        self._failure_abort_threshold = 20   # abort scan when provider is fully blocked

    async def _fetch_bars(
        self, symbol: str, exchange: str, start: datetime, end: datetime
    ):
        """Fetch 1-year daily bars with scan-level memoization (keyed by date)."""
        key = (symbol, exchange, start.date().isoformat(), end.date().isoformat())
        cached = self._bars_cache.get(key)
        if cached is not None:
            return cached
        try:
            bars = await self.provider.get_historical_ohlcv(
                symbol, exchange, start, end, interval="1d"
            )
        except Exception:
            self._consecutive_failures += 1
            if self._consecutive_failures >= self._failure_abort_threshold:
                raise RuntimeError(
                    "Market data provider unavailable (20 consecutive failures) — aborting scan"
                )
            raise
        self._consecutive_failures = 0
        self._bars_cache[key] = bars
        return bars


    async def run_full_scan(self, db: AsyncSession) -> List[int]:
        """
        Run a complete market scan. Returns list of new recommendation IDs.
        """
        logger.info("MarketScanner: starting full scan")
        start_time = datetime.utcnow()

        # Load dynamic strategy weights from DB
        weights = await self._load_strategy_weights(db)
        scorer = CompositeScorer(strategy_weights=weights)

        # Get Nifty50 benchmark data for RS calculation
        nifty_close = await self._get_benchmark(Exchange.NSE.value)

        # Get universe of stocks to scan
        universe = await self._get_universe(db)
        logger.info(f"MarketScanner: scanning {len(universe)} stocks")

        # Compute RS ranks across universe for relative strength percentile
        rs_scores = await self._compute_universe_rs(universe, nifty_close)

        # Determine market regime
        market_regime = await self._detect_market_regime(nifty_close)
        logger.info(f"MarketScanner: market regime = {market_regime}")

        # Persist regime/breadth snapshot so the API reports the real value
        await self._record_market_condition(db, nifty_close, market_regime, len(universe))

        new_rec_ids: List[int] = []
        semaphore = asyncio.Semaphore(3)  # low concurrency — Yahoo rate-limits datacenter IPs

        skipped_data = 0
        skipped_low_score = 0
        failed = 0

        async def process_stock(stock: Stock) -> Optional[int]:
            nonlocal skipped_data, skipped_low_score, failed
            async with semaphore:
                try:
                    result = await self._process_single_stock(
                        stock, scorer, nifty_close, rs_scores, market_regime
                    )
                except DataUnavailableError as e:
                    skipped_data += 1
                    logger.warning(f"No data for {stock.symbol}: {str(e)[:200]}")
                    return None
                except RuntimeError:
                    raise   # provider fully blocked — abort the scan
                except Exception as e:
                    failed += 1
                    logger.warning(f"Skipping {stock.symbol}: {e}", exc_info=True)
                    return None
                if result is None:
                    skipped_low_score += 1
                return result

        tasks = [process_stock(stock) for stock in universe]
        try:
            results = await asyncio.gather(*tasks, return_exceptions=False)
        except RuntimeError as e:
            logger.error(f"MarketScanner: ABORTED — {e}")
            return new_rec_ids

        new_rec_ids = [r for r in results if r is not None]
        elapsed = (datetime.utcnow() - start_time).total_seconds()
        logger.info(
            f"MarketScanner: scan complete — {len(new_rec_ids)} recommendations "
            f"({skipped_low_score} below threshold, {skipped_data} no data, "
            f"{failed} errors) in {elapsed:.1f}s"
        )

        return new_rec_ids

    async def _process_single_stock(
        self,
        stock: Stock,
        scorer: CompositeScorer,
        nifty_close: Optional[pd.Series],
        rs_scores: Dict[str, float],
        market_regime: str,
    ) -> Optional[int]:
        """Process one stock through the full pipeline. Returns recommendation ID or None.

        Writes through its own DB session so concurrent stock tasks never share
        a single AsyncSession (which is not safe under interleaved commits).
        """
        # Fetch 1 year of daily data (cached — shared with the RS pre-pass)
        end = datetime.utcnow()
        start = end - timedelta(days=365)

        # stock.exchange is a plain string column — pass it straight through
        bars = await self._fetch_bars(stock.symbol, stock.exchange, start, end)

        if len(bars) < 50:
            return None  # Insufficient history

        # Build OHLCV DataFrame
        df = pd.DataFrame([{
            "open": b.open, "high": b.high, "low": b.low,
            "close": b.close, "volume": b.volume,
        } for b in bars])
        df.index = pd.DatetimeIndex([b.timestamp for b in bars])
        df = df.sort_index()

        # Get delivery % from latest bar
        delivery_pct = bars[-1].delivery_pct if bars else None

        # RS rank percentile for this stock
        rs_rank = rs_scores.get(stock.symbol, 50.0)

        # Compute all technical features
        tech = compute_technical_features(
            df, nifty_close=nifty_close,
            delivery_pct=delivery_pct,
            rs_rank_percentile=rs_rank,
        )

        # Get fundamentals (optional — frequently blocked on datacenter IPs)
        fund = None
        if settings.SCAN_FETCH_FUNDAMENTALS:
            try:
                fund = await self.provider.get_fundamentals(stock.symbol, stock.exchange)
            except DataUnavailableError:
                fund = None

        # Score
        composite = scorer.compute(tech, fund, market_regime)

        # EXIT signals close open positions; they are never stored as new
        # recommendations (the entry/exit engine has no valid plan for EXIT).
        if composite.signal == "EXIT":
            closed = await self._close_active_positions(stock)
            if closed:
                logger.info(
                    f"EXIT signal for {stock.symbol} (score {composite.total_score:.1f}) — "
                    f"closed {closed} active recommendation(s)"
                )
            return None

        # Only generate recommendations above minimum threshold
        if composite.signal == "NO_TRADE":
            return None
        if composite.total_score < settings.MIN_WATCH_SCORE:
            return None

        # Compute entry/exit plan
        plan = self.engine.compute(tech, composite.signal)
        if not plan.is_valid and composite.signal == "BUY":
            # Downgrade to WATCH if setup is weak
            composite.signal = "WATCH"
            plan = self.engine.compute(tech, "WATCH")
        if not plan.is_valid:
            return None  # setup does not meet minimum risk/reward — skip

        async with AsyncSessionLocal() as db:
            # Check for duplicate: don't create new BUY rec if one is already active
            existing = await db.execute(
                select(Recommendation)
                .where(Recommendation.stock_id == stock.id)
                .where(Recommendation.status == RecommendationStatus.ACTIVE)
                .where(Recommendation.signal == SignalType(composite.signal))
                .limit(1)
            )
            if existing.scalar_one_or_none():
                return None  # already active recommendation

            # Build and save recommendation
            rec = Recommendation(
                stock_id=stock.id,
                signal=SignalType(composite.signal),
                status=RecommendationStatus.ACTIVE,
                price_at_signal=tech.close,
                entry_price_low=plan.entry_low,
                entry_price_high=plan.entry_high,
                stop_loss=plan.stop_loss,
                target1=plan.target1,
                target2=plan.target2,
                trailing_stop_loss=plan.trailing_stop_loss,
                risk_reward_ratio=plan.risk_reward_ratio,
                position_size_pct=plan.position_size_pct,
                risk_per_trade_pct=plan.risk_per_trade_pct,
                suggested_holding_days=plan.suggested_holding_days,
                composite_score=round(composite.total_score, 2),
                signal_strategies={
                    name: round(s.score, 2)
                    for name, s in composite.strategy_scores.items()
                },
                technical_scores={
                    "rsi": tech.rsi_14,
                    "adx": tech.adx_14,
                    "rs_rank": tech.rs_rank_percentile,
                    "vol_ratio": tech.volume_ratio_20d,
                    "trend": tech.trend_strength,
                },
                fundamental_scores={
                    "pe": fund.pe_ratio if fund else None,
                    "roe": fund.roe if fund else None,
                    "revenue_growth": fund.revenue_growth_yoy if fund else None,
                } if fund else {},
                institutional_scores={
                    "delivery_pct": tech.delivery_pct,
                    "obv_trend": tech.obv_trend,
                },
                ai_explanation=self._build_explanation(stock, tech, composite, plan),
                data_source=DataSourceType.DELAYED_15MIN,
                data_timestamp=datetime.utcnow(),
                generated_at=datetime.utcnow(),
            )

            db.add(rec)
            await db.flush()
            rec_id = rec.id
            await db.commit()

        logger.info(
            f"New recommendation: {stock.symbol} {composite.signal} "
            f"score={composite.total_score:.1f} RR={plan.risk_reward_ratio}"
        )
        return rec_id

    async def _close_active_positions(self, stock: Stock) -> int:
        """Mark any ACTIVE BUY/WATCH recommendation for this stock as exited,
        and settle any OPEN user orders tied to those recommendations."""
        from sqlalchemy import update
        from app.services.performance.outcome_tracker import close_open_orders_for_recommendation
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Recommendation)
                .where(Recommendation.stock_id == stock.id)
                .where(Recommendation.status == RecommendationStatus.ACTIVE)
                .where(Recommendation.signal.in_([SignalType.BUY, SignalType.WATCH]))
            )
            recs = result.scalars().all()
            closed = 0
            for rec in recs:
                exit_price = rec.price_at_signal
                try:
                    quote = await self.provider.get_quote(stock.symbol, stock.exchange)
                    exit_price = quote.ltp
                except Exception:
                    pass
                await db.execute(
                    update(Recommendation)
                    .where(Recommendation.id == rec.id)
                    .values(
                        status=RecommendationStatus.MANUAL_EXIT,
                        closed_at=datetime.utcnow(),
                        close_reason="EXIT_SIGNAL",
                        close_price=exit_price,
                    )
                )
                await close_open_orders_for_recommendation(db, rec.id, exit_price)
                closed += 1
            await db.commit()
            return closed

    def _build_explanation(
        self,
        stock: Stock,
        tech: TechnicalFeatures,
        composite,
        plan: EntryExitPlan,
    ) -> str:
        """Generate a concise explanation for the signal (without LLM — fast path)."""
        lines = [
            f"{stock.name} ({stock.symbol}) — {composite.signal} signal (score {composite.total_score:.0f}/100).",
        ]
        if composite.top_reasons:
            lines.append("Key factors: " + "; ".join(composite.top_reasons[:2]) + ".")
        if composite.disqualifiers:
            lines.append("Risks: " + "; ".join(composite.disqualifiers) + ".")
        if plan.is_valid:
            lines.append(
                f"Entry ₹{plan.entry_low}–{plan.entry_high}, "
                f"Stop ₹{plan.stop_loss}, "
                f"Target 1 ₹{plan.target1}, Target 2 ₹{plan.target2}. "
                f"R:R {plan.risk_reward_ratio:.1f}."
            )
        return " ".join(lines)

    async def _load_strategy_weights(self, db: AsyncSession) -> Dict[str, float]:
        result = await db.execute(select(StrategyWeight))
        rows = result.scalars().all()
        return {row.strategy_name: row.current_weight for row in rows}

    async def _record_market_condition(
        self,
        db: AsyncSession,
        nifty_close: Optional[pd.Series],
        market_regime: str,
        scanned: int,
    ) -> None:
        """Persist one MarketCondition row per IST day (upsert) so the API can
        report the regime/breadth actually observed during the last scan."""
        ist_day = datetime.now(IST).date()
        day_key = (
            IST.localize(datetime(ist_day.year, ist_day.month, ist_day.day))
            .astimezone(pytz.utc)
            .replace(tzinfo=None)
        )

        existing = await db.execute(
            select(MarketCondition).where(MarketCondition.date == day_key).limit(1)
        )
        row = existing.scalar_one_or_none()

        last_close = float(nifty_close.iloc[-1]) if nifty_close is not None and len(nifty_close) else None
        change_pct = None
        if nifty_close is not None and len(nifty_close) >= 2:
            change_pct = (float(nifty_close.iloc[-1]) - float(nifty_close.iloc[-2])) / float(nifty_close.iloc[-2]) * 100

        if row:
            row.nifty_close = last_close or row.nifty_close
            row.nifty_change_pct = change_pct if change_pct is not None else row.nifty_change_pct
            row.regime = market_regime
            row.notes = f"Scanned {scanned} stocks"
        else:
            db.add(MarketCondition(
                date=day_key,
                nifty_close=last_close,
                nifty_change_pct=change_pct,
                regime=market_regime,
                notes=f"Scanned {scanned} stocks",
            ))
        await db.commit()

    async def _get_benchmark(self, exchange: str) -> Optional[pd.Series]:
        """Fetch Nifty50 close series for RS calculation."""
        try:
            end = datetime.utcnow()
            start = end - timedelta(days=365)
            bars = await self._fetch_bars("NIFTY50", exchange, start, end)
            if bars:
                return pd.Series([b.close for b in bars])
        except Exception as e:
            logger.warning(f"Could not fetch Nifty50 benchmark: {e}")
        return None

    async def _get_universe(self, db: AsyncSession) -> List[Stock]:
        result = await db.execute(
            select(Stock).where(Stock.is_active == True).limit(settings.SCAN_UNIVERSE_SIZE)
        )
        return result.scalars().all()

    async def _compute_universe_rs(
        self, universe: List[Stock], nifty_close: Optional[pd.Series]
    ) -> Dict[str, float]:
        """
        Batch-fetch 90-day returns for the universe and compute percentile RS ranks.
        Falls back gracefully per symbol on data errors.
        """
        if nifty_close is None or len(nifty_close) < 90:
            return {stock.symbol: 50.0 for stock in universe}

        # Same 1-year window as the per-stock pipeline so the scan-level
        # bar cache serves both passes (one Yahoo download per symbol).
        end = datetime.utcnow()
        start = end - timedelta(days=365)
        raw_rs: Dict[str, float] = {}
        semaphore = asyncio.Semaphore(3)   # low concurrency — Yahoo edge limits

        async def _fetch_rs(stock: Stock):
            async with semaphore:
                try:
                    bars = await self._fetch_bars(stock.symbol, stock.exchange, start, end)
                    if len(bars) < 90:
                        return
                    close = pd.Series([b.close for b in bars])
                    bench = nifty_close.iloc[-len(close):] if len(nifty_close) > len(close) else nifty_close
                    from app.ml.features.technical import relative_strength
                    rs = relative_strength(close, bench, 90)
                    raw_rs[stock.symbol] = rs
                except RuntimeError:
                    raise   # provider fully blocked — abort the scan
                except Exception:
                    pass

        await asyncio.gather(*[_fetch_rs(s) for s in universe])

        if not raw_rs:
            return {stock.symbol: 50.0 for stock in universe}

        # Convert raw RS values to 0–100 percentile ranks
        sorted_symbols = sorted(raw_rs, key=lambda s: raw_rs[s])
        n = len(sorted_symbols)
        percentiles = {sym: (i / max(n - 1, 1)) * 100 for i, sym in enumerate(sorted_symbols)}
        return {s.symbol: percentiles.get(s.symbol, 50.0) for s in universe}

    async def _detect_market_regime(self, nifty_close: Optional[pd.Series]) -> str:
        """
        Simple regime detection from Nifty trend.
        Returns: BULL / BEAR / SIDEWAYS
        """
        if nifty_close is None or len(nifty_close) < 50:
            return "SIDEWAYS"

        close = nifty_close
        last = float(close.iloc[-1])
        ma50 = float(close.rolling(50).mean().iloc[-1])
        ma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else ma50

        chg_20d = (last - float(close.iloc[-20])) / float(close.iloc[-20]) * 100 if len(close) >= 20 else 0

        if last > ma50 > ma200 and chg_20d > 0:
            return "BULL"
        elif last < ma50 < ma200 and chg_20d < 0:
            return "BEAR"
        else:
            return "SIDEWAYS"
