"""
Entry and Exit Engine.

Given a TechnicalFeatures snapshot, computes:
  - Optimal entry zone (low, high)
  - Stop-loss (ATR-based + structure-based)
  - Target 1 and Target 2 (R:R multiples)
  - Trailing stop-loss
  - Position size (% of portfolio)
  - Risk-to-reward ratio
  - Expected holding period

Generates signals ONLY when R:R >= MIN_RISK_REWARD_RATIO.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import math

from app.ml.features.technical import TechnicalFeatures
from app.core.config import settings


@dataclass
class EntryExitPlan:
    signal: str                    # BUY / WATCH / EXIT / NO_TRADE
    current_price: float
    entry_low: float
    entry_high: float
    stop_loss: float
    target1: float
    target2: float
    trailing_stop_loss: float
    risk_reward_ratio: float
    position_size_pct: float       # % of total portfolio
    risk_per_trade_pct: float
    suggested_holding_days: int
    entry_method: str              # IMMEDIATE / LIMIT / BREAKOUT
    stop_loss_method: str
    is_valid: bool                 # False if R:R < minimum
    rejection_reason: Optional[str] = None


class EntryExitEngine:
    """
    Computes trade parameters from technical features.
    All calculations are deterministic and verifiable.
    """

    def __init__(
        self,
        min_rr: float = None,
        target1_rr: float = None,
        target2_rr: float = None,
        atr_mult: float = None,
        risk_per_trade_pct: float = None,
    ):
        self.min_rr = min_rr or settings.MIN_RISK_REWARD_RATIO
        self.t1_rr = target1_rr or settings.DEFAULT_TARGET1_RR
        self.t2_rr = target2_rr or settings.DEFAULT_TARGET2_RR
        self.atr_mult = atr_mult or settings.DEFAULT_STOP_LOSS_ATR_MULT
        self.risk_pct = risk_per_trade_pct or settings.DEFAULT_RISK_PER_TRADE_PCT

    def compute(self, tech: TechnicalFeatures, signal: str) -> EntryExitPlan:
        """
        Compute entry/exit parameters for a given signal and technical snapshot.
        """
        price = tech.close
        atr = tech.atr_14

        if signal in ("NO_TRADE", "EXIT"):
            return self._no_trade(price, signal, "No valid setup or exit signal")

        # ── Entry Zone ───────────────────────────────────────────────────────
        entry_method = "LIMIT"
        if tech.volume_breakout and tech.change_pct > 1:
            # Already breaking out — allow immediate entry slightly above current
            entry_low = price * 0.997
            entry_high = price * 1.005
            entry_method = "IMMEDIATE"
        elif tech.near_support:
            # Buy at support
            entry_low = tech.support * 0.995
            entry_high = tech.support * 1.015
        elif tech.pct_from_52w_high > -5:
            # Breakout zone
            entry_low = price * 0.995
            entry_high = price * 1.01
            entry_method = "BREAKOUT"
        else:
            # Standard: buy within 1–2% of current price
            entry_low = price * 0.99
            entry_high = price * 1.015

        # Use midpoint for R:R calculations
        entry_ref = (entry_low + entry_high) / 2

        # ── Stop Loss ────────────────────────────────────────────────────────
        # Method 1: ATR-based
        atr_stop = entry_ref - (self.atr_mult * atr)

        # Method 2: Structure-based (below support or recent swing low)
        structure_stop = tech.support * 0.985   # 1.5% below support

        # Method 3: % from entry (5% hard floor)
        pct_stop = entry_ref * 0.95

        # Use the highest (closest to entry) of ATR and structure stops
        # but not higher than 7% from entry
        raw_stop = max(atr_stop, structure_stop)
        max_risk_stop = entry_ref * 0.93  # hard max 7% risk
        stop_loss = max(raw_stop, max_risk_stop)
        stop_loss = min(stop_loss, entry_ref * 0.98)   # don't stop too tight either (< 2%)
        stop_method = "ATR + Structure"

        # ── Validate stop ────────────────────────────────────────────────────
        risk = entry_ref - stop_loss
        if risk <= 0:
            return self._no_trade(price, signal, "Stop-loss calculation error: risk <= 0")

        risk_pct = risk / entry_ref * 100
        if risk_pct > 8:
            return self._no_trade(price, signal, f"Stop too wide ({risk_pct:.1f}%); R:R unfavorable")

        # ── Targets ──────────────────────────────────────────────────────────
        target1 = entry_ref + (risk * self.t1_rr)
        target2 = entry_ref + (risk * self.t2_rr)

        # Cap targets at resistance if relevant
        if tech.resistance > entry_ref and target2 > tech.resistance * 1.1:
            target2 = tech.resistance * 1.08
        if target1 > target2:
            target1 = entry_ref + risk * 1.5  # minimum 1.5R target1

        # ── Trailing Stop-Loss ───────────────────────────────────────────────
        # Set initial trailing stop at 1.5x ATR below entry; tighten to 1x ATR after target1
        trailing_stop = entry_ref - (1.5 * atr)
        trailing_stop = max(trailing_stop, stop_loss)

        # ── Risk:Reward ──────────────────────────────────────────────────────
        rr1 = (target1 - entry_ref) / (risk + 1e-10)
        rr2 = (target2 - entry_ref) / (risk + 1e-10)
        primary_rr = rr1  # use T1 as primary R:R gate

        if primary_rr < self.min_rr:
            return self._no_trade(price, signal, f"R:R {primary_rr:.2f} below minimum {self.min_rr}")

        # ── Position Sizing (fixed fractional) ──────────────────────────────
        # Risk per trade = X% of portfolio
        # Shares = (portfolio * risk%) / (entry - stop)
        # We express size as portfolio % directly:
        position_size_pct = self.risk_pct / (risk_pct + 1e-10) * 100
        position_size_pct = min(position_size_pct, 10.0)   # cap at 10% of portfolio

        # ── Holding Period ───────────────────────────────────────────────────
        # Faster trending stocks held shorter; range-bound longer
        if tech.trend_strength == "STRONG" and tech.volume_breakout:
            holding_days = 10
        elif tech.trend_strength == "STRONG":
            holding_days = 20
        elif tech.trend_strength == "MODERATE":
            holding_days = 30
        else:
            holding_days = 45  # swing trade / positional

        return EntryExitPlan(
            signal=signal,
            current_price=price,
            entry_low=round(entry_low, 2),
            entry_high=round(entry_high, 2),
            stop_loss=round(stop_loss, 2),
            target1=round(target1, 2),
            target2=round(target2, 2),
            trailing_stop_loss=round(trailing_stop, 2),
            risk_reward_ratio=round(primary_rr, 2),
            position_size_pct=round(position_size_pct, 2),
            risk_per_trade_pct=round(risk_pct, 2),
            suggested_holding_days=holding_days,
            entry_method=entry_method,
            stop_loss_method=stop_method,
            is_valid=True,
        )

    def _no_trade(self, price: float, signal: str, reason: str) -> EntryExitPlan:
        return EntryExitPlan(
            signal="NO_TRADE" if signal != "EXIT" else "EXIT",
            current_price=price,
            entry_low=price,
            entry_high=price,
            stop_loss=price * 0.95,
            target1=price * 1.10,
            target2=price * 1.20,
            trailing_stop_loss=price * 0.97,
            risk_reward_ratio=0.0,
            position_size_pct=0.0,
            risk_per_trade_pct=0.0,
            suggested_holding_days=0,
            entry_method="NONE",
            stop_loss_method="NONE",
            is_valid=False,
            rejection_reason=reason,
        )
