"""
Pydantic response schemas for the recommendation API.
"""
from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class StockInfo(BaseModel):
    id: int
    symbol: str
    name: str
    exchange: str
    sector: Optional[str] = None

    model_config = {"from_attributes": True}


class RecommendationCard(BaseModel):
    """
    Compact recommendation card shown in Today's Picks and My Recommendations.
    Exactly the fields the app displays.
    """
    id: int
    stock: StockInfo
    signal: str                        # BUY / WATCH / EXIT / HOLD
    status: str
    current_price: float               # price at signal generation (delayed)
    entry_low: float
    entry_high: float
    stop_loss: float
    target1: float
    target2: float
    risk_reward_ratio: float
    suggested_holding_days: Optional[int]
    composite_score: float
    ai_explanation: Optional[str]
    data_source: str
    data_timestamp: Optional[datetime]
    generated_at: datetime

    # Data freshness warning
    data_delay_warning: str = "Data is delayed ~15 minutes. Verify before trading."

    model_config = {"from_attributes": True}


class RecommendationDetail(RecommendationCard):
    """Full detail view — adds strategy breakdown and outcome tracking."""
    trailing_stop_loss: Optional[float]
    position_size_pct: Optional[float]
    risk_per_trade_pct: Optional[float]
    signal_strategies: Optional[Dict[str, float]]
    technical_scores: Optional[Dict]
    fundamental_scores: Optional[Dict]
    institutional_scores: Optional[Dict]

    # Outcome
    entry_achieved: Optional[bool]
    entry_achieved_at: Optional[datetime]
    target1_achieved: Optional[bool]
    target2_achieved: Optional[bool]
    stoploss_triggered: Optional[bool]
    max_profit_pct: Optional[float]
    max_drawdown_pct: Optional[float]
    realized_pnl_pct: Optional[float]
    actual_holding_days: Optional[int]
    closed_at: Optional[datetime]
    close_reason: Optional[str]


class TodaysPicks(BaseModel):
    """Response for Today's Picks screen."""
    scan_date: str
    market_regime: str
    total_scanned: int
    market_open: bool = False
    market_state: str = "CLOSED"          # OPEN / PRE_MARKET / CLOSED
    market_status_label: str = ""
    last_scan_at: Optional[datetime] = None
    recommendations: List[RecommendationCard]
    disclaimer: str


class PerformanceSummary(BaseModel):
    """Response for Performance screen."""
    total_recommendations: int
    active: int
    closed: int

    # Profitability
    win_rate_pct: float
    avg_profit_pct: float
    avg_loss_pct: float
    expectancy_pct: float              # (win_rate × avg_profit) + (loss_rate × avg_loss)
    max_drawdown_pct: float
    best_trade_pct: float
    worst_trade_pct: float

    # Portfolio (user orders) — real P&L of what the user actually traded
    orders_open: Optional[int] = None
    orders_closed: Optional[int] = None
    orders_realized_pnl: Optional[float] = None
    orders_unrealized_pnl: Optional[float] = None
    orders_invested_value: Optional[float] = None
    as_of: Optional[datetime] = None

    # By signal type
    buy_win_rate: Optional[float]
    watch_win_rate: Optional[float]

    # Strategy performance
    strategy_performance: List[Dict]   # [{name, win_rate, avg_pnl, weight, signals}]

    # Market condition performance
    bull_win_rate: Optional[float]
    bear_win_rate: Optional[float]

    # Time metrics
    avg_holding_days: Optional[float]
    best_sector: Optional[str]

    disclaimer: str = (
        "Performance is based on simulated/paper-trade outcomes. "
        "Past performance does not guarantee future results. "
        "All losing trades are included. No data has been modified."
    )


class AIQueryRequest(BaseModel):
    question: str = Field(..., min_length=5, max_length=500)
    symbols: Optional[List[str]] = Field(default=None, max_length=5)


class AIQueryResponse(BaseModel):
    answer: str
    data_sources: List[str]
    data_timestamp: str
    disclaimer: str
    data_delay: str
