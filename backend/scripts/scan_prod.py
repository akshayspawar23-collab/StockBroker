"""Run a full market scan + outcome tracking from this machine against the
production Railway Postgres.

Why this exists: Yahoo rate-limits Railway's datacenter IP with 429s, so the
in-container scanner cannot fetch OHLCV reliably. This machine's IP is not
blocked. The scanner writes recommendations directly into production Postgres
through Railway's public TCP proxy, so the app sees signals immediately.

Usage (from backend/):
    .venv/bin/python scripts/scan_prod.py

Credentials are read from ~/.config/stockbroker/prod_db.url (never committed).
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

# Make the backend package importable when invoked as `python scripts/scan_prod.py`
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CRED_FILE = Path.home() / ".config" / "stockbroker" / "prod_db.url"


def load_prod_url() -> str:
    url = CRED_FILE.read_text().strip()
    if not url:
        sys.exit(f"Missing credentials file: {CRED_FILE}")
    # Environment variables take precedence over backend/.env in pydantic-settings,
    # so exporting DATABASE_URL here switches the whole app stack to production.
    os.environ["DATABASE_URL"] = url
    return url


async def main() -> None:
    load_prod_url()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    logging.getLogger("yfinance").setLevel(logging.WARNING)

    # Import after DATABASE_URL is exported so settings bind to production
    from app.db.base import AsyncSessionLocal, engine, Base
    from app.db.seed import seed_stocks
    from app.data_providers.yfinance_provider import YFinanceProvider
    from app.services.scanner import MarketScanner
    from app.services.performance.outcome_tracker import OutcomeTracker

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        await seed_stocks(db)

    provider = YFinanceProvider()

    async with AsyncSessionLocal() as db:
        ids = await MarketScanner(provider=provider).run_full_scan(db)
        print(f"SCAN: {len(ids)} new recommendations")

    async with AsyncSessionLocal() as db:
        result = await OutcomeTracker(provider=provider).run(db)
        print(f"TRACK: {result}")


if __name__ == "__main__":
    asyncio.run(main())
