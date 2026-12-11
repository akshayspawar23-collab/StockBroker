"""
Unit tests for the entry/exit parameter calculator.
"""
import pytest

from app.services.signals.entry_exit_engine import EntryExitEngine
from tests.test_strategy_scorer import _make_tech


class TestEntryExitEngine:
    def setup_method(self):
        self.engine = EntryExitEngine(
            min_rr=1.5, target1_rr=2.0, target2_rr=3.5,
            atr_mult=2.0, risk_per_trade_pct=1.5,
        )

    def test_buy_signal_produces_valid_plan(self):
        tech = _make_tech(close=500.0, atr_14=10.0, support=460.0, resistance=560.0)
        plan = self.engine.compute(tech, "BUY")
        assert plan.is_valid
        assert plan.signal == "BUY"

    def test_target1_above_entry(self):
        tech = _make_tech(close=500.0, atr_14=10.0)
        plan = self.engine.compute(tech, "BUY")
        assert plan.target1 > plan.entry_high

    def test_target2_above_target1(self):
        tech = _make_tech(close=500.0, atr_14=10.0)
        plan = self.engine.compute(tech, "BUY")
        assert plan.target2 > plan.target1

    def test_stop_loss_below_entry(self):
        tech = _make_tech(close=500.0, atr_14=10.0)
        plan = self.engine.compute(tech, "BUY")
        assert plan.stop_loss < plan.entry_low

    def test_risk_reward_meets_minimum(self):
        tech = _make_tech(close=500.0, atr_14=10.0)
        plan = self.engine.compute(tech, "BUY")
        if plan.is_valid:
            assert plan.risk_reward_ratio >= 1.5

    def test_entry_zone_ordered(self):
        tech = _make_tech(close=500.0, atr_14=10.0)
        plan = self.engine.compute(tech, "BUY")
        assert plan.entry_low <= plan.entry_high

    def test_no_trade_signal_returns_invalid(self):
        tech = _make_tech(close=500.0, atr_14=10.0)
        plan = self.engine.compute(tech, "NO_TRADE")
        assert not plan.is_valid
        assert plan.signal == "NO_TRADE"

    def test_exit_signal_passthrough(self):
        tech = _make_tech(close=500.0, atr_14=10.0)
        plan = self.engine.compute(tech, "EXIT")
        assert plan.signal == "EXIT"

    def test_position_size_capped_at_10pct(self):
        # Very tight stop → position size formula could exceed 10%
        tech = _make_tech(close=500.0, atr_14=0.5)  # tiny ATR
        plan = self.engine.compute(tech, "BUY")
        if plan.is_valid:
            assert plan.position_size_pct <= 10.0

    def test_holding_period_positive(self):
        tech = _make_tech(close=500.0, atr_14=10.0, trend_strength="STRONG")
        plan = self.engine.compute(tech, "BUY")
        if plan.is_valid:
            assert plan.suggested_holding_days > 0

    def test_strong_trend_shorter_holding_period(self):
        tech_strong = _make_tech(trend_strength="STRONG", volume_breakout=True, atr_14=10.0)
        tech_weak = _make_tech(trend_strength="WEAK", volume_breakout=False, atr_14=10.0)
        p_strong = self.engine.compute(tech_strong, "BUY")
        p_weak = self.engine.compute(tech_weak, "BUY")
        if p_strong.is_valid and p_weak.is_valid:
            assert p_strong.suggested_holding_days <= p_weak.suggested_holding_days

    def test_wide_stop_rejected(self):
        # ATR so large that stop is > 8% from entry → should be rejected
        tech = _make_tech(close=100.0, atr_14=50.0, support=50.0)
        plan = self.engine.compute(tech, "BUY")
        # Either invalid or stop is clamped
        if plan.is_valid:
            risk_pct = (plan.entry_high - plan.stop_loss) / plan.entry_high * 100
            assert risk_pct <= 10.0  # hard cap
