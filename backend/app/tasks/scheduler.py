"""
Background task scheduler.
Runs market scans and outcome tracking on IST market hours schedule.

Schedule:
  - 08:30 IST: Pre-market scan (using previous day's data)
  - 09:30 IST: Market open scan
  - 15:30 IST: End-of-day scan
  - Every 30 minutes (09:30–15:30): Outcome tracking
  - 20:00 IST: Strategy weight recalculation (self-learning)
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime

import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.db.base import AsyncSessionLocal
from app.data_providers.yfinance_provider import YFinanceProvider
from app.services.scanner import MarketScanner
from app.services.performance.outcome_tracker import OutcomeTracker
from app.services.performance.strategy_learner import StrategyLearner

logger = logging.getLogger(__name__)

IST = pytz.timezone("Asia/Kolkata")


async def run_market_scan():
    logger.info("Scheduled market scan starting...")
    async with AsyncSessionLocal() as db:
        provider = YFinanceProvider()
        scanner = MarketScanner(provider=provider)
        try:
            rec_ids = await scanner.run_full_scan(db)
            logger.info(f"Scheduled scan complete: {len(rec_ids)} new recommendations")
        except Exception as e:
            logger.error(f"Scheduled scan failed: {e}", exc_info=True)


async def run_outcome_tracking():
    logger.info("Scheduled outcome tracking starting...")
    async with AsyncSessionLocal() as db:
        provider = YFinanceProvider()
        tracker = OutcomeTracker(provider=provider)
        try:
            result = await tracker.run(db)
            logger.info(f"Outcome tracking complete: {result}")
        except Exception as e:
            logger.error(f"Outcome tracking failed: {e}", exc_info=True)


async def run_strategy_learning():
    logger.info("Self-learning weight update starting...")
    async with AsyncSessionLocal() as db:
        learner = StrategyLearner()
        try:
            weights = await learner.run(db)
            logger.info(f"Strategy weights updated: {weights}")
        except Exception as e:
            logger.error(f"Strategy learning failed: {e}", exc_info=True)


def create_scheduler() -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=IST)

    # Morning scan: 8:30 AM IST (before market open)
    scheduler.add_job(
        run_market_scan,
        CronTrigger(hour=8, minute=30, timezone=IST),
        id="morning_scan",
        name="Pre-market scan",
        replace_existing=True,
    )

    # Market-open scan: 9:30 AM IST
    scheduler.add_job(
        run_market_scan,
        CronTrigger(hour=9, minute=30, timezone=IST),
        id="open_scan",
        name="Market open scan",
        replace_existing=True,
    )

    # End-of-day scan: 3:45 PM IST
    scheduler.add_job(
        run_market_scan,
        CronTrigger(hour=15, minute=45, timezone=IST),
        id="eod_scan",
        name="End-of-day scan",
        replace_existing=True,
    )

    # Outcome tracking: every 30 minutes during market hours (9:00 – 16:00 IST, Mon–Fri)
    scheduler.add_job(
        run_outcome_tracking,
        CronTrigger(minute="0,30", hour="9-16", day_of_week="mon-fri", timezone=IST),
        id="outcome_tracking",
        name="Outcome tracking",
        replace_existing=True,
    )

    # Self-learning: 8:00 PM IST daily
    scheduler.add_job(
        run_strategy_learning,
        CronTrigger(hour=20, minute=0, timezone=IST),
        id="strategy_learning",
        name="Strategy weight update",
        replace_existing=True,
    )

    return scheduler
