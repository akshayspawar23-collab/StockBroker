"""Application configuration — works with SQLite locally and PostgreSQL on Railway."""
from __future__ import annotations
from functools import lru_cache
from typing import List, Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_ENV: Literal["development", "staging", "production"] = "development"
    SECRET_KEY: str = "dev-secret-key-change-in-production-32chars"
    ALLOWED_ORIGINS: str = "*"

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",")]

    # Railway sets DATABASE_URL automatically for PostgreSQL add-on.
    # Locally we default to SQLite — no server required.
    DATABASE_URL: str = "sqlite+aiosqlite:///./stockbroker.db"

    @property
    def async_database_url(self) -> str:
        """Return async-compatible URL regardless of Railway vs local."""
        url = self.DATABASE_URL
        # Railway gives postgres:// — upgrade to asyncpg dialect
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif url.startswith("postgresql://") and "+asyncpg" not in url:
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url

    @property
    def is_sqlite(self) -> bool:
        return "sqlite" in self.DATABASE_URL

    # AI (optional)
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o"

    # Market data
    MARKET_DATA_PROVIDER: str = "yfinance"

    # Yahoo blocks the quoteSummary endpoint from many datacenter IPs with 429/401.
    # Disable fundamentals on Railway to conserve rate budget (scoring degrades gracefully).
    SCAN_FETCH_FUNDAMENTALS: bool = True

    # Signal engine
    MIN_BUY_SCORE: float = 65.0
    MIN_WATCH_SCORE: float = 50.0
    SCAN_UNIVERSE_SIZE: int = 200

    # Risk
    DEFAULT_RISK_PER_TRADE_PCT: float = 1.5
    DEFAULT_STOP_LOSS_ATR_MULT: float = 2.0
    DEFAULT_TARGET1_RR: float = 2.0
    DEFAULT_TARGET2_RR: float = 3.5
    MIN_RISK_REWARD_RATIO: float = 1.5

    # Compliance
    DISCLAIMER_ENABLED: bool = True
    SEBI_RA_NUMBER: str = ""

    # NSE trading holidays (comma-separated ISO dates), e.g.
    # "2026-01-26,2026-03-04". Empty = weekday-only check.
    NSE_HOLIDAYS: str = ""

    # Railway / production
    PORT: int = 8000


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
