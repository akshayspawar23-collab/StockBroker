"""
Abstract base class for all market data providers.
Concrete providers (yfinance, Zerodha, Upstox, Alpha Vantage) implement this interface.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class OHLCV:
    symbol: str
    exchange: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int
    delivery_volume: Optional[int] = None
    delivery_pct: Optional[float] = None
    is_delayed: bool = True            # always flag data latency
    data_source: str = "unknown"


@dataclass
class Quote:
    symbol: str
    exchange: str
    ltp: float                         # last traded price
    open: float
    high: float
    low: float
    prev_close: float
    volume: int
    timestamp: datetime
    is_delayed: bool = True
    data_source: str = "unknown"
    bid: Optional[float] = None
    ask: Optional[float] = None


@dataclass
class FundamentalData:
    symbol: str
    pe_ratio: Optional[float] = None
    pb_ratio: Optional[float] = None
    roe: Optional[float] = None
    roce: Optional[float] = None
    debt_to_equity: Optional[float] = None
    revenue_growth_yoy: Optional[float] = None
    profit_growth_yoy: Optional[float] = None
    eps_ttm: Optional[float] = None
    book_value: Optional[float] = None
    dividend_yield: Optional[float] = None
    promoter_holding_pct: Optional[float] = None
    fii_holding_pct: Optional[float] = None
    dii_holding_pct: Optional[float] = None
    public_holding_pct: Optional[float] = None
    market_cap_cr: Optional[float] = None
    data_as_of: Optional[datetime] = None


class MarketDataProvider(ABC):
    """
    All data providers must implement this interface.
    Never fabricate prices. If data is unavailable, raise DataUnavailableError.
    """

    @abstractmethod
    async def get_quote(self, symbol: str, exchange: str = "NSE") -> Quote:
        """Get the latest quote. Must indicate if delayed."""
        ...

    @abstractmethod
    async def get_historical_ohlcv(
        self,
        symbol: str,
        exchange: str,
        start: datetime,
        end: datetime,
        interval: str = "1d",   # 1d | 1h | 15m
    ) -> List[OHLCV]:
        """Return OHLCV bars. Must never fill gaps with fabricated data."""
        ...

    @abstractmethod
    async def get_fundamentals(self, symbol: str, exchange: str) -> FundamentalData:
        ...

    @abstractmethod
    async def get_universe(self, exchange: str = "NSE") -> List[Dict]:
        """Return list of {symbol, name, sector, isin} for the exchange."""
        ...

    async def health_check(self) -> bool:
        """Return True if provider is reachable."""
        return True


class DataUnavailableError(Exception):
    """Raised when a provider cannot supply requested data."""
    def __init__(self, provider: str, symbol: str, reason: str):
        self.provider = provider
        self.symbol = symbol
        self.reason = reason
        super().__init__(f"[{provider}] Data unavailable for {symbol}: {reason}")
