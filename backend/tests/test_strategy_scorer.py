"""
Unit tests for the composite strategy scoring engine.
Tests signal generation logic without any DB or API calls.
"""
import pytest
from unittest.mock import MagicMock

from app.services.signals.strategy_scorer import (
    CANSLIMStrategy,
    MinerviniTrendStrategy,
    TurtleTrendStrategy,
    MomentumFactorStrategy,
    VolumeAccumulationStrategy,
    QualityValueStrategy,
    MeanReversionStrategy,
    CompositeScorer,
)
from app.ml.features.technical import TechnicalFeatures
from app.data_providers.base import FundamentalData


def _make_tech(**overrides) -> TechnicalFeatures:
    """Build a TechnicalFeatures with strong BUY defaults, then apply overrides."""
    defaults = dict(
        close=500.0, prev_close=490.0, change_pct=2.04,
        high_52w=510.0, low_52w=300.0,
        pct_from_52w_high=-2.0, pct_from_52w_low=66.7,
        above_ema21=True, above_ema50=True, above_ema150=True, above_ema200=True,
        all_emas_aligned=True,
        ema21_slope=1.5, ema50_slope=0.8,
        adx_14=32.0, trend_strength="STRONG",
        rsi_14=58.0, rsi_overbought=False, rsi_oversold=False,
        macd_bullish=True, macd_histogram=2.5,
        stoch_k=65.0, stoch_d=55.0, stoch_bullish=True,
        atr_14=12.0, atr_pct=2.4,
        bb_width=0.08, bb_position=0.65,
        volume_ratio_20d=2.5, volume_breakout=True,
        obv_trend="UP", delivery_pct=55.0,
        support=460.0, resistance=520.0,
        near_support=False, near_resistance=False,
        rs_vs_nifty_90d=0.15, rs_rank_percentile=85.0,
    )
    defaults.update(overrides)
    return TechnicalFeatures(**defaults)


def _make_fund(**overrides) -> FundamentalData:
    defaults = dict(
        symbol="TEST",
        pe_ratio=20.0, pb_ratio=3.0, roe=0.22,
        debt_to_equity=0.3,
        revenue_growth_yoy=0.20, profit_growth_yoy=0.30,
        eps_ttm=25.0, book_value=160.0,
        market_cap_cr=50000.0,
    )
    defaults.update(overrides)
    return FundamentalData(**defaults)


class TestCANSLIMStrategy:
    def test_strong_growth_stock_scores_high(self):
        tech = _make_tech()
        fund = _make_fund()
        result = CANSLIMStrategy().score(tech, fund)
        assert result.score >= 60
        assert result.direction == "BUY"

    def test_no_fundamentals_still_scores(self):
        tech = _make_tech()
        result = CANSLIMStrategy().score(tech, None)
        assert isinstance(result.score, float)
        assert 0 <= result.score <= 100

    def test_weak_stock_scores_low(self):
        tech = _make_tech(
            rs_rank_percentile=20.0,
            volume_breakout=False, volume_ratio_20d=0.8,
            pct_from_52w_high=-40.0, delivery_pct=10.0,
        )
        fund = _make_fund(profit_growth_yoy=-0.20, revenue_growth_yoy=-0.10)
        result = CANSLIMStrategy().score(tech, fund)
        assert result.score < 40

    def test_score_bounded(self):
        tech = _make_tech()
        fund = _make_fund()
        result = CANSLIMStrategy().score(tech, fund)
        assert 0 <= result.score <= 100


class TestMinerviniTrendStrategy:
    def test_all_8_criteria_scores_100(self):
        tech = _make_tech(
            above_ema21=True, above_ema50=True, above_ema150=True, above_ema200=True,
            all_emas_aligned=True, ema50_slope=1.0,
            pct_from_52w_high=-3.0, pct_from_52w_low=40.0,
            rs_rank_percentile=80.0,
        )
        result = MinerviniTrendStrategy().score(tech)
        assert result.score >= 90
        assert result.direction == "BUY"

    def test_below_200ema_disqualifies(self):
        tech = _make_tech(
            above_ema150=False, above_ema200=False,
            above_ema21=False, above_ema50=False,
        )
        result = MinerviniTrendStrategy().score(tech)
        assert result.score <= 20
        assert result.direction != "BUY"

    def test_partial_criteria_watch(self):
        tech = _make_tech(
            above_ema150=True, above_ema200=True,
            above_ema21=False, above_ema50=False,
            all_emas_aligned=False,
            rs_rank_percentile=50.0,
        )
        result = MinerviniTrendStrategy().score(tech)
        assert result.direction in ("WATCH", "NEUTRAL", "BUY")


class TestTurtleTrendStrategy:
    def test_breakout_scores_high(self):
        tech = _make_tech(
            adx_14=35.0, trend_strength="STRONG",
            pct_from_52w_high=-1.0,
            volume_breakout=True, all_emas_aligned=True,
        )
        result = TurtleTrendStrategy().score(tech)
        assert result.score >= 65
        assert result.direction == "BUY"

    def test_no_trend_scores_low(self):
        tech = _make_tech(
            adx_14=10.0, trend_strength="NO_TREND",
            pct_from_52w_high=-35.0, volume_breakout=False,
            volume_ratio_20d=0.9, all_emas_aligned=False,
        )
        result = TurtleTrendStrategy().score(tech)
        assert result.score < 40


class TestVolumeAccumulationStrategy:
    def test_accumulation_signal(self):
        tech = _make_tech(
            obv_trend="UP", volume_breakout=True,
            volume_ratio_20d=2.8, delivery_pct=60.0, change_pct=1.5,
        )
        result = VolumeAccumulationStrategy().score(tech)
        assert result.score >= 55
        assert result.direction == "BUY"

    def test_distribution_signal(self):
        tech = _make_tech(
            obv_trend="DOWN", volume_ratio_20d=2.5,
            change_pct=-2.0, delivery_pct=15.0,
        )
        result = VolumeAccumulationStrategy().score(tech)
        assert result.score < 40

    def test_low_delivery_penalized(self):
        tech_high = _make_tech(delivery_pct=65.0)
        tech_low = _make_tech(delivery_pct=10.0)
        s_high = VolumeAccumulationStrategy().score(tech_high)
        s_low = VolumeAccumulationStrategy().score(tech_low)
        assert s_high.score > s_low.score


class TestQualityValueStrategy:
    def test_greenblatt_quality_scores_high(self):
        fund = _make_fund(roe=0.28, pe_ratio=14.0, pb_ratio=1.8, debt_to_equity=0.1)
        tech = _make_tech()
        result = QualityValueStrategy().score(tech, fund)
        assert result.score >= 60
        assert result.direction == "BUY"

    def test_no_fundamentals_returns_neutral(self):
        tech = _make_tech()
        result = QualityValueStrategy().score(tech, None)
        assert result.direction == "NEUTRAL"
        assert result.confidence == 0.0

    def test_high_debt_penalized(self):
        fund_good = _make_fund(debt_to_equity=0.1)
        fund_bad = _make_fund(debt_to_equity=2.5)
        tech = _make_tech()
        s_good = QualityValueStrategy().score(tech, fund_good)
        s_bad = QualityValueStrategy().score(tech, fund_bad)
        assert s_good.score > s_bad.score


class TestMeanReversionStrategy:
    def test_oversold_at_support_scores_high(self):
        tech = _make_tech(
            rsi_14=25.0, rsi_oversold=True,
            near_support=True, bb_position=0.1,
            stoch_k=18.0, stoch_bullish=True,
        )
        result = MeanReversionStrategy().score(tech)
        assert result.score >= 50

    def test_overbought_scores_low(self):
        tech = _make_tech(rsi_14=78.0, rsi_oversold=False, near_support=False)
        result = MeanReversionStrategy().score(tech)
        assert result.score < 30

    def test_oversold_in_downtrend_capped(self):
        # Oversold in downtrend is risky — score should be capped
        tech = _make_tech(
            rsi_14=22.0, rsi_oversold=True,
            above_ema200=False, above_ema150=False,
        )
        result = MeanReversionStrategy().score(tech)
        assert result.score <= 45  # capped


class TestCompositeScorer:
    def test_strong_stock_generates_buy(self):
        tech = _make_tech()
        fund = _make_fund()
        scorer = CompositeScorer()
        result = scorer.compute(tech, fund, market_regime="BULL")
        assert result.signal == "BUY"
        assert result.total_score >= 60

    def test_score_bounded(self):
        tech = _make_tech()
        fund = _make_fund()
        scorer = CompositeScorer()
        result = scorer.compute(tech, fund)
        assert 0 <= result.total_score <= 100

    def test_bear_market_reduces_score(self):
        tech = _make_tech()
        fund = _make_fund()
        scorer = CompositeScorer()
        bull_result = scorer.compute(tech, fund, market_regime="BULL")
        bear_result = scorer.compute(tech, fund, market_regime="BEAR")
        assert bear_result.total_score < bull_result.total_score

    def test_weak_stock_no_trade(self):
        tech = _make_tech(
            above_ema200=False, above_ema150=False, above_ema50=False, above_ema21=False,
            all_emas_aligned=False, adx_14=8.0, trend_strength="NO_TREND",
            rsi_14=35.0, volume_breakout=False, volume_ratio_20d=0.6,
            rs_rank_percentile=15.0, rs_vs_nifty_90d=-0.20,
            obv_trend="DOWN", pct_from_52w_high=-45.0,
        )
        fund = _make_fund(roe=0.03, pe_ratio=80.0, debt_to_equity=3.0, profit_growth_yoy=-0.30)
        scorer = CompositeScorer()
        result = scorer.compute(tech, fund, market_regime="BEAR")
        assert result.signal in ("NO_TRADE", "EXIT", "WATCH")

    def test_all_strategies_scored(self):
        tech = _make_tech()
        fund = _make_fund()
        scorer = CompositeScorer()
        result = scorer.compute(tech, fund)
        expected_strategies = {
            "CAN_SLIM", "MINERVINI_TREND", "TURTLE_TREND",
            "MOMENTUM_FACTOR", "VOLUME_ACCUMULATION", "QUALITY_VALUE", "MEAN_REVERSION",
        }
        assert expected_strategies == set(result.strategy_scores.keys())

    def test_custom_weights_applied(self):
        tech = _make_tech()
        fund = _make_fund()
        # Heavily weight mean reversion (which scores low for trending stock)
        custom_weights = {
            "MEAN_REVERSION": 10.0,
            "CAN_SLIM": 0.1,
            "MINERVINI_TREND": 0.1,
            "TURTLE_TREND": 0.1,
            "MOMENTUM_FACTOR": 0.1,
            "VOLUME_ACCUMULATION": 0.1,
            "QUALITY_VALUE": 0.1,
        }
        scorer_default = CompositeScorer()
        scorer_custom = CompositeScorer(strategy_weights=custom_weights)
        default_result = scorer_default.compute(tech, fund)
        custom_result = scorer_custom.compute(tech, fund)
        # Custom weights should produce a different score
        assert default_result.total_score != custom_result.total_score

    def test_exit_votes_trigger_exit_signal(self):
        tech = _make_tech(
            above_ema200=False, above_ema150=False,
            rs_vs_nifty_90d=-0.25, obv_trend="DOWN",
            rsi_14=22.0, volume_ratio_20d=2.5, change_pct=-3.0,
        )
        scorer = CompositeScorer()
        result = scorer.compute(tech, None, market_regime="BEAR")
        # With enough negative signals, should not be BUY
        assert result.signal != "BUY"
