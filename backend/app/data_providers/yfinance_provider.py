"""
Yahoo Finance data provider.
Data is delayed ~15 minutes for NSE/BSE. This is clearly flagged on every record.
"""
from __future__ import annotations

import asyncio
import random
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import logging

import pandas as pd
import yfinance as yf

from app.data_providers.base import (
    DataUnavailableError,
    FundamentalData,
    MarketDataProvider,
    OHLCV,
    Quote,
)

logger = logging.getLogger(__name__)

# NSE suffix ".NS", BSE suffix ".BO"
_EXCHANGE_SUFFIX = {"NSE": ".NS", "BSE": ".BO"}

# Index benchmarks are NOT suffixed on Yahoo — they use caret tickers.
# Mapping common alias names to the correct Yahoo index symbols.
_INDEX_SYMBOLS = {
    "NIFTY50": "^NSEI",
    "NIFTY": "^NSEI",
    "NSEI": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "SENSEX": "^BSESN",
}

# Top 500 NSE stocks by approximate market cap (symbol list for initial universe)
# This is populated from NSE's publicly available bhavcopy / indices data
NSE_TOP_SYMBOLS = [
    "RELIANCE", "TCS", "HDFCBANK", "ICICIBANK", "INFY", "HINDUNILVR", "ITC",
    "SBIN", "BHARTIARTL", "KOTAKBANK", "LT", "AXISBANK", "ASIANPAINT", "MARUTI",
    "SUNPHARMA", "TITAN", "ULTRACEMCO", "BAJFINANCE", "NESTLEIND", "WIPRO",
    "ONGC", "NTPC", "POWERGRID", "COALINDIA", "TECHM", "HCLTECH", "DIVISLAB",
    "DRREDDY", "CIPLA", "APOLLOHOSP", "ADANIENT", "ADANIPORTS", "BAJAJFINSV",
    "BPCL", "BRITANNIA", "GRASIM", "HEROMOTOCO", "HINDALCO", "INDUSINDBK",
    "JSWSTEEL", "M&M", "EICHERMOT", "TMPV", "TATASTEEL", "TATACONSUM",
    "SBILIFE", "HDFCLIFE", "ICICIGI", "PIIND", "MUTHOOTFIN", "PAGEIND",
    "UNITDSPR", "BERGEPAINT", "HAVELLS", "MARICO", "DABUR", "GODREJCP",
    "TRENT", "NYKAA", "DMART", "ETERNAL", "PAYTM", "POLICYBZR", "IRCTC",
    "DEEPAKNTR", "PIDILITIND", "ABBOTINDIA", "AUROPHARMA", "TORNTPHARM",
    "ALKEM", "LALPATHLAB", "METROPOLIS", "FORTIS", "NARAYANA", "MAXHEALTH",
    "CUMMINSIND", "VOLTAS", "BLUEDART", "CONCOR", "VBL", "RADICO",
    "JUBLFOOD", "WESTLIFE", "DEVYANI", "SAPPHIRE", "BARBEQUE",
    "HFCL", "RAILTEL", "RVNL", "IRFC", "RECLTD", "PFC",
    "BANKBARODA", "PNB", "CANBK", "FEDERALBNK", "IDFCFIRSTB",
    "MFSL", "ABSLAMC", "NUVOCO", "JKCEMENT", "SHREECEM",
    "VEDL", "NMDC", "SAIL", "MOIL", "NATIONALUM",
    "LTTS", "COFORGE", "MPHASIS", "PERSISTENT",
    "ZYDUSLIFE", "IPCALAB", "AJANTPHARM", "NATCOPHARM", "GLENMARK",
    "ESCORTS", "ASHOKLEY", "FORCE", "MOTHERSON", "BALKRISIND",
    "APOLLOTYRE", "MRF", "CEATLTD", "JKTYRE", "GOODYEAR",
    "PHOENIXLTD", "SOBHA", "PRESTIGE", "GODREJPROP", "OBEROIRLTY",
    "JUBILANT", "SRF", "NOCIL", "BASF",
    "ASTRAL", "SUPREMEIND", "PRINCEPIPE",
    "DIXON", "AMBER", "VGUARD", "CROMPTON", "POLYCAB",
    "TATAPOWER", "CESC", "TORNTPOWER", "ADANIGREEN", "GREENKO",
    "IEX", "CAMS", "CDSL", "BSE", "MCX",
    "IREDA", "NHPC", "SJVN",
    "OFSS", "RINFRA", "360ONE", "IIFL", "MOTILALOFS",
    "ANGELONE", "FINCABLES", "KEI", "RRKABEL",
    "NIFTY50", "BANKNIFTY",
]


class YFinanceProvider(MarketDataProvider):
    """
    Yahoo Finance implementation.
    All quotes are DELAYED ~15 minutes. Never represented as real-time.
    """

    SOURCE_NAME = "Yahoo Finance (15-min delayed)"

    def _yf_symbol(self, symbol: str, exchange: str) -> str:
        clean = symbol.upper().strip()
        # Index benchmarks (e.g. NIFTY50 → ^NSEI) — never suffixed
        if clean in _INDEX_SYMBOLS or clean.startswith("^"):
            return _INDEX_SYMBOLS.get(clean, clean)
        suffix = _EXCHANGE_SUFFIX.get((exchange or "NSE").upper(), ".NS")
        return f"{clean}{suffix}"

    async def get_quote(self, symbol: str, exchange: str = "NSE") -> Quote:
        yf_sym = self._yf_symbol(symbol, exchange)
        try:
            loop = asyncio.get_running_loop()
            ticker = await loop.run_in_executor(None, lambda: yf.Ticker(yf_sym))
            info = await loop.run_in_executor(None, lambda: ticker.fast_info)

            ltp = getattr(info, "last_price", None)
            if ltp is None or ltp == 0:
                raise DataUnavailableError(self.SOURCE_NAME, symbol, "No price data returned")

            return Quote(
                symbol=symbol,
                exchange=exchange,
                ltp=float(ltp),
                open=float(getattr(info, "open", ltp) or ltp),
                high=float(getattr(info, "day_high", ltp) or ltp),
                low=float(getattr(info, "day_low", ltp) or ltp),
                prev_close=float(getattr(info, "previous_close", ltp) or ltp),
                volume=int(getattr(info, "three_month_average_volume", 0) or 0),
                timestamp=datetime.utcnow(),
                is_delayed=True,
                data_source=self.SOURCE_NAME,
            )
        except DataUnavailableError:
            raise
        except Exception as e:
            raise DataUnavailableError(self.SOURCE_NAME, symbol, str(e))

    # Retry pacing for datacenter IPs (Yahoo rate-limits cloud hosts with 429s)
    _RETRY_DELAYS = (2, 8, 25, 60)   # seconds, applied after each empty/blocked result

    async def _download_bars(
        self,
        yf_sym: str,
        start: datetime,
        end: datetime,
        interval: str,
    ) -> pd.DataFrame:
        """Download OHLCV with retry/backoff. Raises DataUnavailableError on final failure."""
        loop = asyncio.get_running_loop()
        last_error: Optional[Exception] = None

        for attempt, delay in enumerate(self._RETRY_DELAYS + (None,), start=1):
            # Smooth request bursts so Yahoo's edge does not trip mid-scan
            await asyncio.sleep(random.uniform(0.05, 0.35))
            try:
                df: pd.DataFrame = await loop.run_in_executor(
                    None,
                    lambda: yf.download(
                        yf_sym,
                        start=start.strftime("%Y-%m-%d"),
                        end=end.strftime("%Y-%m-%d"),
                        interval=interval,
                        progress=False,
                        auto_adjust=True,
                    ),
                )
            except Exception as e:  # network / decode errors
                last_error = e
                df = pd.DataFrame()

            if df is not None and not df.empty:
                return df

            if delay is None:
                break
            logger.warning(
                f"[{yf_sym}] empty/blocked download (attempt {attempt}); "
                f"retrying in {delay}s"
            )
            await asyncio.sleep(delay)

        raise DataUnavailableError(
            self.SOURCE_NAME,
            yf_sym,
            f"No price data after {len(self._RETRY_DELAYS) + 1} attempts "
            f"(last error: {last_error})",
        )

    async def get_historical_ohlcv(
        self,
        symbol: str,
        exchange: str,
        start: datetime,
        end: datetime,
        interval: str = "1d",
    ) -> List[OHLCV]:
        yf_sym = self._yf_symbol(symbol, exchange)
        try:
            df = await self._download_bars(yf_sym, start, end, interval)

            # Flatten multi-level columns from newer yfinance versions
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [col[0].lower() for col in df.columns]
            else:
                df.columns = [c.lower() for c in df.columns]

            df = df.dropna(subset=["close"])
            bars: List[OHLCV] = []
            for ts, row in df.iterrows():
                bars.append(
                    OHLCV(
                        symbol=symbol,
                        exchange=exchange,
                        timestamp=pd.Timestamp(ts).to_pydatetime(),
                        open=float(row.get("open", row["close"])),
                        high=float(row.get("high", row["close"])),
                        low=float(row.get("low", row["close"])),
                        close=float(row["close"]),
                        volume=int(row.get("volume", 0)),
                        is_delayed=True,
                        data_source=self.SOURCE_NAME,
                    )
                )
            return bars
        except DataUnavailableError:
            raise
        except Exception as e:
            raise DataUnavailableError(self.SOURCE_NAME, symbol, str(e))

    async def get_fundamentals(self, symbol: str, exchange: str) -> FundamentalData:
        yf_sym = self._yf_symbol(symbol, exchange)
        try:
            loop = asyncio.get_running_loop()
            ticker = await loop.run_in_executor(None, lambda: yf.Ticker(yf_sym))
            info = await loop.run_in_executor(None, lambda: ticker.info)

            return FundamentalData(
                symbol=symbol,
                pe_ratio=info.get("trailingPE"),
                pb_ratio=info.get("priceToBook"),
                roe=info.get("returnOnEquity"),
                roce=None,  # not in yfinance
                debt_to_equity=info.get("debtToEquity"),
                revenue_growth_yoy=info.get("revenueGrowth"),
                profit_growth_yoy=info.get("earningsGrowth"),
                eps_ttm=info.get("trailingEps"),
                book_value=info.get("bookValue"),
                dividend_yield=info.get("dividendYield"),
                promoter_holding_pct=None,  # not in yfinance; use NSE disclosures
                fii_holding_pct=None,
                dii_holding_pct=None,
                market_cap_cr=(info.get("marketCap", 0) or 0) / 1e7,  # USD → approx INR crores
                data_as_of=datetime.utcnow(),
            )
        except Exception as e:
            raise DataUnavailableError(self.SOURCE_NAME, symbol, str(e))

    async def get_universe(self, exchange: str = "NSE") -> List[Dict]:
        """Return curated stock universe. Expandable via NSE bhavcopy."""
        return [
            {"symbol": sym, "name": sym, "exchange": exchange, "sector": "Unknown"}
            for sym in NSE_TOP_SYMBOLS
            if sym not in ("NIFTY50", "BANKNIFTY")
        ]
