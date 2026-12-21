"""ORM models — SQLite-compatible (no PostgreSQL-specific types)."""
from __future__ import annotations
import enum
from datetime import datetime
from sqlalchemy import (
    BigInteger, Boolean, Column, DateTime, Enum,
    Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.types import JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.db.base import Base


class SignalType(str, enum.Enum):
    BUY = "BUY"
    WATCH = "WATCH"
    EXIT = "EXIT"
    HOLD = "HOLD"
    NO_TRADE = "NO_TRADE"


class Exchange(str, enum.Enum):
    NSE = "NSE"
    BSE = "BSE"


class RecommendationStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    TARGET1_HIT = "TARGET1_HIT"
    TARGET2_HIT = "TARGET2_HIT"
    STOPLOSS_HIT = "STOPLOSS_HIT"
    EXPIRED = "EXPIRED"
    MANUAL_EXIT = "MANUAL_EXIT"


class DataSourceType(str, enum.Enum):
    REALTIME = "REALTIME"
    DELAYED_15MIN = "DELAYED_15MIN"
    EOD = "EOD"
    HISTORICAL = "HISTORICAL"


class Stock(Base):
    __tablename__ = "stocks"
    id = Column(Integer, primary_key=True, index=True)
    symbol = Column(String(20), nullable=False, index=True)
    exchange = Column(String(10), nullable=False, default="NSE")
    name = Column(String(200), nullable=False)
    sector = Column(String(100))
    industry = Column(String(100))
    isin = Column(String(12))
    market_cap_cr = Column(Float)
    is_nifty50 = Column(Boolean, default=False)
    is_nifty500 = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    yfinance_symbol = Column(String(30))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, onupdate=datetime.utcnow)

    recommendations = relationship("Recommendation", back_populates="stock")

    __table_args__ = (
        UniqueConstraint("symbol", "exchange", name="uq_stock_symbol_exchange"),
    )


class Recommendation(Base):
    __tablename__ = "recommendations"
    id = Column(Integer, primary_key=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=False, index=True)

    signal = Column(String(10), nullable=False, index=True)
    status = Column(String(20), default="ACTIVE", index=True)

    generated_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    price_at_signal = Column(Float, nullable=False)
    entry_price_low = Column(Float, nullable=False)
    entry_price_high = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=False)
    target1 = Column(Float, nullable=False)
    target2 = Column(Float, nullable=False)
    trailing_stop_loss = Column(Float)
    risk_reward_ratio = Column(Float, nullable=False)
    suggested_holding_days = Column(Integer)
    position_size_pct = Column(Float)
    risk_per_trade_pct = Column(Float)

    composite_score = Column(Float)
    signal_strategies = Column(JSON)
    technical_scores = Column(JSON)
    fundamental_scores = Column(JSON)
    institutional_scores = Column(JSON)
    ai_explanation = Column(Text)

    data_source = Column(String(20), nullable=False, default="DELAYED_15MIN")
    data_timestamp = Column(DateTime)

    # Outcome tracking — written once, never modified retroactively
    entry_achieved = Column(Boolean)
    entry_achieved_at = Column(DateTime)
    entry_achieved_price = Column(Float)
    target1_achieved = Column(Boolean)
    target1_achieved_at = Column(DateTime)
    target2_achieved = Column(Boolean)
    target2_achieved_at = Column(DateTime)
    stoploss_triggered = Column(Boolean)
    stoploss_triggered_at = Column(DateTime)
    max_profit_pct = Column(Float)
    max_drawdown_pct = Column(Float)
    realized_pnl_pct = Column(Float)
    actual_holding_days = Column(Integer)
    closed_at = Column(DateTime)
    close_price = Column(Float)
    close_reason = Column(String(50))

    stock = relationship("Stock", back_populates="recommendations")
    strategy_outcomes = relationship("StrategyOutcome", back_populates="recommendation")

    __table_args__ = (
        Index("ix_rec_stock_signal", "stock_id", "signal"),
        Index("ix_rec_status_signal", "status", "signal"),
    )


class StrategyOutcome(Base):
    __tablename__ = "strategy_outcomes"
    id = Column(Integer, primary_key=True, index=True)
    recommendation_id = Column(Integer, ForeignKey("recommendations.id"), nullable=False, index=True)
    strategy_name = Column(String(100), nullable=False, index=True)
    strategy_score = Column(Float)
    weight_at_signal = Column(Float)
    signal_contributed = Column(String(10))
    outcome_pnl_pct = Column(Float)
    outcome_correct = Column(Boolean)
    recommendation = relationship("Recommendation", back_populates="strategy_outcomes")


class StrategyWeight(Base):
    __tablename__ = "strategy_weights"
    id = Column(Integer, primary_key=True, index=True)
    strategy_name = Column(String(100), nullable=False, unique=True)
    current_weight = Column(Float, nullable=False, default=1.0)
    baseline_weight = Column(Float, default=1.0)
    win_rate_30d = Column(Float)
    win_rate_90d = Column(Float)
    avg_pnl_30d = Column(Float)
    avg_pnl_90d = Column(Float)
    sharpe_30d = Column(Float)
    total_signals = Column(Integer, default=0)
    total_wins = Column(Integer, default=0)
    last_updated = Column(DateTime)
    updated_at = Column(DateTime, default=datetime.utcnow)


class MarketCondition(Base):
    __tablename__ = "market_conditions"
    id = Column(Integer, primary_key=True, index=True)
    date = Column(DateTime, nullable=False, unique=True, index=True)
    nifty_close = Column(Float)
    nifty_change_pct = Column(Float)
    advance_decline_ratio = Column(Float)
    market_breadth = Column(Float)
    fear_greed_index = Column(Float)
    regime = Column(String(30))
    fii_net_buy_cr = Column(Float)
    dii_net_buy_cr = Column(Float)
    top_sectors = Column(JSON)
    notes = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)


class Order(Base):
    """A user's actual purchase against a recommendation.

    The recommendation lifecycle tracks the engine's own signal; an Order
    records what the user really bought, at what price, and stores realized
    P&L when it is sold (manually or auto-closed by the outcome tracker).
    """
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    recommendation_id = Column(Integer, ForeignKey("recommendations.id"), nullable=True, index=True)
    stock_id = Column(Integer, ForeignKey("stocks.id"), nullable=True, index=True)
    symbol = Column(String(20), nullable=False, index=True)

    quantity = Column(Float, nullable=False)
    buy_price = Column(Float, nullable=False)
    bought_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    status = Column(String(10), default="OPEN", nullable=False, index=True)  # OPEN / CLOSED
    sell_price = Column(Float)
    sold_at = Column(DateTime)
    realized_pnl = Column(Float)       # absolute ₹ P&L for the sold quantity
    realized_pnl_pct = Column(Float)  # percent vs buy price
    notes = Column(Text)

    # Exit plan frozen at purchase time (copied from the linked signal, or
    # synthesized for manually added portfolio stocks). Own columns so manual
    # positions carry a plan even with no recommendation attached.
    stop_loss = Column(Float)
    target1 = Column(Float)
    target2 = Column(Float)
    suggested_holding_days = Column(Integer)
    exit_note = Column(Text)

    # Last-known market price for this holding, refreshed by outcome tracking.
    # Lets the API serve position P&L even when live quotes are unavailable
    # (Yahoo blocks datacenter IPs), keeping the Positions screen populated.
    last_price = Column(Float)
    last_price_at = Column(DateTime)

    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_order_status_symbol", "status", "symbol"),
    )
