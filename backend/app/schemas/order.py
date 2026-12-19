"""Pydantic schemas for the user orders (portfolio) API."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class OrderCreate(BaseModel):
    recommendation_id: Optional[int] = None
    symbol: str = Field(min_length=1, max_length=20)
    quantity: float = Field(gt=0)
    buy_price: float = Field(gt=0)
    bought_at: Optional[datetime] = None
    notes: Optional[str] = Field(default=None, max_length=500)


class OrderSell(BaseModel):
    sell_price: Optional[float] = Field(default=None, gt=0)
    quantity: Optional[float] = Field(default=None, gt=0)


class OrderUpdate(BaseModel):
    quantity: Optional[float] = Field(default=None, gt=0)
    buy_price: Optional[float] = Field(default=None, gt=0)
    notes: Optional[str] = Field(default=None, max_length=500)


class OrderOut(BaseModel):
    id: int
    recommendation_id: Optional[int] = None
    symbol: str
    name: Optional[str] = None
    quantity: float
    buy_price: float
    bought_at: datetime
    status: str
    sell_price: Optional[float] = None
    sold_at: Optional[datetime] = None
    realized_pnl: Optional[float] = None
    realized_pnl_pct: Optional[float] = None
    notes: Optional[str] = None

    # Live/derived fields (populated by the API when a quote is available)
    current_price: Optional[float] = None
    unrealized_pnl: Optional[float] = None
    unrealized_pnl_pct: Optional[float] = None
    investment_value: Optional[float] = None

    # Linked signal plan snapshot — sell guidance for this position
    signal: Optional[str] = None
    stop_loss: Optional[float] = None
    target1: Optional[float] = None
    target2: Optional[float] = None
    suggested_holding_days: Optional[int] = None
    exit_note: Optional[str] = None
    close_reason: Optional[str] = None
