"""Scanner API — trigger and monitor market scans."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.base import get_db

router = APIRouter(prefix="/scanner", tags=["Scanner"])


@router.post("/run")
async def trigger_scan(
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Trigger a full market scan. Returns immediately; scan runs in background."""
    from app.data_providers.yfinance_provider import YFinanceProvider
    from app.services.scanner import MarketScanner
    from app.db.base import AsyncSessionLocal

    async def _run():
        async with AsyncSessionLocal() as session:
            provider = YFinanceProvider()
            scanner = MarketScanner(provider=provider)
            await scanner.run_full_scan(session)

    background_tasks.add_task(_run)
    return {"message": "Market scan started in background", "status": "running"}


@router.post("/track-outcomes")
async def track_outcomes(background_tasks: BackgroundTasks):
    """Manually trigger outcome tracking for all active recommendations."""
    from app.data_providers.yfinance_provider import YFinanceProvider
    from app.services.performance.outcome_tracker import OutcomeTracker
    from app.db.base import AsyncSessionLocal

    async def _run():
        async with AsyncSessionLocal() as session:
            provider = YFinanceProvider()
            tracker = OutcomeTracker(provider=provider)
            await tracker.run(session)

    background_tasks.add_task(_run)
    return {"message": "Outcome tracking started", "status": "running"}
