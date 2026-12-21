"""
FastAPI application — SQLite locally, PostgreSQL on Railway.
Scheduler embedded: market scans run on IST market hours automatically.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime

import sqlalchemy
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.db.base import engine, Base, AsyncSessionLocal
from app.api.v1 import recommendations, ai, scanner, stocks, orders

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

DISCLAIMER = (
    "Educational and informational signals only. NOT investment advice. "
    "Data delayed ~15 minutes. Consult a SEBI-registered Research Analyst before investing."
)

# ── Scheduler ─────────────────────────────────────────────────────────────────

_scheduler = None


def _upgrade_schema(sync_conn) -> None:
    """Lightweight forward migration for tables created by older deployments.

    create_all only creates missing tables — it never adds columns to existing
    ones — so orders created before the exit-plan columns shipped must be
    altered in place. SQL below is valid on both SQLite and PostgreSQL.
    """
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    if "orders" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("orders")}
    additions = {
        "stop_loss": "ALTER TABLE orders ADD COLUMN stop_loss FLOAT",
        "target1": "ALTER TABLE orders ADD COLUMN target1 FLOAT",
        "target2": "ALTER TABLE orders ADD COLUMN target2 FLOAT",
        "suggested_holding_days": "ALTER TABLE orders ADD COLUMN suggested_holding_days INT",
        "exit_note": "ALTER TABLE orders ADD COLUMN exit_note TEXT",
        "last_price": "ALTER TABLE orders ADD COLUMN last_price FLOAT",
        "last_price_at": "ALTER TABLE orders ADD COLUMN last_price_at TIMESTAMP",
    }
    for column, ddl in additions.items():
        if column not in existing:
            sync_conn.execute(text(ddl))



def _start_scheduler():
    global _scheduler
    try:
        import pytz
        from apscheduler.schedulers.asyncio import AsyncIOScheduler
        from apscheduler.triggers.cron import CronTrigger

        IST = pytz.timezone("Asia/Kolkata")
        _scheduler = AsyncIOScheduler(timezone=IST)

        async def _scan():
            from app.data_providers.yfinance_provider import YFinanceProvider
            from app.services.scanner import MarketScanner
            async with AsyncSessionLocal() as db:
                result = await MarketScanner(YFinanceProvider()).run_full_scan(db)
                logger.info(f"Scheduled scan: {len(result)} recommendations")

        async def _track():
            from app.data_providers.yfinance_provider import YFinanceProvider
            from app.services.performance.outcome_tracker import OutcomeTracker
            async with AsyncSessionLocal() as db:
                result = await OutcomeTracker(YFinanceProvider()).run(db)
                logger.info(f"Outcome tracking: {result}")

        async def _learn():
            from app.services.performance.strategy_learner import StrategyLearner
            async with AsyncSessionLocal() as db:
                weights = await StrategyLearner().run(db)
                logger.info(f"Strategy weights updated: {len(weights)}")

        _scheduler.add_job(_scan, CronTrigger(hour=8,  minute=30, timezone=IST), id="morning_scan")
        _scheduler.add_job(_scan, CronTrigger(hour=9,  minute=30, timezone=IST), id="open_scan")
        _scheduler.add_job(_scan, CronTrigger(hour=15, minute=45, timezone=IST), id="eod_scan")
        _scheduler.add_job(
            _track,
            CronTrigger(minute="0,30", hour="9-16", day_of_week="mon-fri", timezone=IST),
            id="outcome_tracking",
        )
        _scheduler.add_job(_learn, CronTrigger(hour=20, minute=0, timezone=IST), id="learning")
        _scheduler.start()
        logger.info("✅ Scheduler started — IST market hours")
    except Exception as e:
        logger.warning(f"Scheduler not started: {e} — use /api/v1/scanner/run manually")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(f"Starting Stock Analyzer backend ({settings.APP_ENV})...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_upgrade_schema)
    logger.info("✅ DB tables ready")

    async with AsyncSessionLocal() as db:
        from app.db.seed import seed_stocks
        await seed_stocks(db)

    _start_scheduler()
    logger.info("✅ Stock Analyzer ready — http://0.0.0.0:{settings.PORT}/docs")
    yield

    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
    logger.info("Backend stopped")


app = FastAPI(
    title="Stock Analyzer — NSE/BSE",
    description=f"Institutional-grade AI stock recommendation engine.\n\n**{DISCLAIMER}**",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(recommendations.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")
app.include_router(scanner.router, prefix="/api/v1")
app.include_router(stocks.router, prefix="/api/v1")
app.include_router(orders.router, prefix="/api/v1")


@app.get("/", include_in_schema=False)
async def root():
    return JSONResponse({
        "service": "Stock Analyzer",
        "version": "1.1.0",
        "status": "running",
        "docs": "/docs",
        "disclaimer": DISCLAIMER,
    })


@app.get("/health", include_in_schema=False)
async def health():
    db_ok = False
    try:
        async with engine.connect() as conn:
            await conn.execute(sqlalchemy.text("SELECT 1"))
        db_ok = True
    except Exception:
        pass
    return {
        "status": "healthy" if db_ok else "degraded",
        "time": datetime.utcnow().isoformat(),
        "db": "sqlite" if settings.is_sqlite else "postgresql",
        "db_connected": db_ok,
        "env": settings.APP_ENV,
    }
