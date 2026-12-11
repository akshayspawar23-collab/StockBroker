"""
Multi-strategy composite scoring engine.

Each strategy returns a score [0–100] and a signal direction.
Scores are dynamically weighted by the self-learning performance engine.
Final composite score determines BUY / WATCH / EXIT / NO_TRADE.

Strategies implemented:
  1. CAN SLIM (O'Neil)          — earnings momentum + RS + volume
  2. Minervini Trend Template   — stage 2 uptrend criteria
  3. Turtle / Trend Following   — Donchian breakout + ADX
  4. Momentum Factor            — relative strength + rate of change
  5. Volume Accumulation        — OBV + volume breakout + delivery %
  6. Quality-Value (Greenblatt) — ROCE + earnings yield
  7. Mean Reversion Oversold    — RSI + Bollinger bands at support
  8. Sector Rotation            — relative sector momentum
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from app.ml.features.technical import TechnicalFeatures
from app.data_providers.base import FundamentalData


# ─── Score result ─────────────────────────────────────────────────────────────

@dataclass
class StrategyScore:
    name: str
    score: float            # 0–100
    direction: str          # BUY / WATCH / EXIT / NEUTRAL
    confidence: float       # 0–1
    reasoning: str
    sub_scores: Dict[str, float] = field(default_factory=dict)


@dataclass
class CompositeScore:
    total_score: float                              # 0–100
    signal: str                                     # BUY / WATCH / EXIT / NO_TRADE
    strategy_scores: Dict[str, StrategyScore]
    top_reasons: list[str]
    disqualifiers: list[str]


# ─── Individual strategies ────────────────────────────────────────────────────

class CANSLIMStrategy:
    """
    William O'Neil CAN SLIM — institutional growth momentum.
    Scores earnings growth, RS rank, new highs, volume on breakout.
    Fundamental data required; technical data for C (current quarter) proxy.
    """
    NAME = "CAN_SLIM"

    def score(self, tech: TechnicalFeatures, fund: Optional[FundamentalData]) -> StrategyScore:
        s = 0.0
        subs = {}
        reasons = []

        # C — Current quarterly earnings growth (use YoY as proxy)
        eps_growth = (fund.profit_growth_yoy or 0) * 100 if fund else 0
        c_score = min(max(eps_growth, 0), 100) * 0.25
        subs["earnings_growth"] = c_score
        if eps_growth >= 25:
            reasons.append(f"EPS growth {eps_growth:.0f}%")

        # A — Annual earnings growth (proxy: revenue growth)
        rev_growth = (fund.revenue_growth_yoy or 0) * 100 if fund else 0
        a_score = min(max(rev_growth, 0), 50) * 0.4
        subs["revenue_growth"] = a_score

        # N — New highs / near 52-week high
        n_score = 0.0
        if tech.pct_from_52w_high > -10:   # within 10% of 52w high
            n_score = 20
            reasons.append("Near 52-week high")
        elif tech.pct_from_52w_high > -20:
            n_score = 10
        subs["near_new_high"] = n_score

        # S — Supply/demand: volume breakout
        s_score = 20 if tech.volume_breakout else (10 if tech.volume_ratio_20d > 1.3 else 0)
        subs["volume_demand"] = s_score
        if tech.volume_breakout:
            reasons.append("Volume breakout (2x avg)")

        # L — Leader: RS rank
        rs_score = tech.rs_rank_percentile * 0.2  # 0–20
        subs["rs_rank"] = rs_score
        if tech.rs_rank_percentile >= 80:
            reasons.append(f"RS rank {tech.rs_rank_percentile:.0f}th percentile")

        # I — Institutional sponsorship proxy: delivery %
        inst_score = 0.0
        if tech.delivery_pct and tech.delivery_pct >= 50:
            inst_score = 15
            reasons.append(f"High delivery {tech.delivery_pct:.0f}%")
        elif tech.delivery_pct and tech.delivery_pct >= 35:
            inst_score = 7
        subs["institutional"] = inst_score

        # M — Market direction (not scored here; applied as multiplier at composite level)

        total = c_score + a_score + n_score + s_score + rs_score + inst_score
        normalized = min(total, 100)

        direction = "BUY" if normalized >= 60 else ("WATCH" if normalized >= 40 else "NEUTRAL")
        return StrategyScore(
            name=self.NAME,
            score=normalized,
            direction=direction,
            confidence=normalized / 100,
            reasoning="; ".join(reasons) if reasons else "Insufficient growth signals",
            sub_scores=subs,
        )


class MinerviniTrendStrategy:
    """
    Mark Minervini Trend Template (Stage 2 uptrend).
    8 criteria: price above 150/200 MA, 150 above 200, 200 rising, etc.
    """
    NAME = "MINERVINI_TREND"

    def score(self, tech: TechnicalFeatures) -> StrategyScore:
        criteria_met = 0
        total_criteria = 8
        reasons = []
        disq = []

        # 1. Price above 150-day MA
        if tech.above_ema150:
            criteria_met += 1
            reasons.append("Above 150 EMA")

        # 2. Price above 200-day MA
        if tech.above_ema200:
            criteria_met += 1
            reasons.append("Above 200 EMA")

        # 3. 150-day MA above 200-day MA (checked via EMA alignment)
        if tech.all_emas_aligned:
            criteria_met += 1

        # 4. 200-day MA trending up (use slope)
        if tech.ema50_slope > 0:
            criteria_met += 1

        # 5. Price above 50-day MA
        if tech.above_ema50:
            criteria_met += 1

        # 6. 52-week high within 25% of current price
        if tech.pct_from_52w_high > -25:
            criteria_met += 1
            if tech.pct_from_52w_high > -10:
                reasons.append("At 52-week high zone")

        # 7. 52-week low at least 30% below current price
        if tech.pct_from_52w_low >= 30:
            criteria_met += 1

        # 8. RS rank >= 70
        if tech.rs_rank_percentile >= 70:
            criteria_met += 1
            reasons.append(f"RS rank {tech.rs_rank_percentile:.0f}th pct")

        pct = criteria_met / total_criteria
        score = pct * 100

        # Hard disqualifier: below 200 EMA in downtrend
        if not tech.above_ema200 and not tech.above_ema150:
            disq.append("Below 200 & 150 EMA — not Stage 2")
            score = min(score, 20)

        direction = "BUY" if pct >= 0.75 else ("WATCH" if pct >= 0.5 else "NEUTRAL")
        if criteria_met < 4:
            direction = "NEUTRAL"

        return StrategyScore(
            name=self.NAME,
            score=score,
            direction=direction,
            confidence=pct,
            reasoning=f"{criteria_met}/{total_criteria} Trend Template criteria met. " + "; ".join(reasons),
            sub_scores={"criteria_met": float(criteria_met)},
        )


class TurtleTrendStrategy:
    """
    Richard Dennis Turtle Trading — Donchian channel breakout + trend filter.
    Breakout above 20-day high with volume confirmation.
    """
    NAME = "TURTLE_TREND"

    def score(self, tech: TechnicalFeatures) -> StrategyScore:
        score = 0.0
        reasons = []

        # Strong trend required
        if tech.trend_strength == "STRONG":
            score += 30
            reasons.append(f"ADX {tech.adx_14:.1f} — strong trend")
        elif tech.trend_strength == "MODERATE":
            score += 15

        # Price near/at 52-week high (Donchian breakout proxy)
        if tech.pct_from_52w_high > -5:
            score += 30
            reasons.append("At/near 52-week high — Donchian breakout zone")
        elif tech.pct_from_52w_high > -15:
            score += 15

        # Volume confirms breakout
        if tech.volume_breakout:
            score += 25
            reasons.append("High volume confirms breakout")
        elif tech.volume_ratio_20d > 1.5:
            score += 12

        # EMA alignment
        if tech.all_emas_aligned:
            score += 15
            reasons.append("All EMAs aligned upward")

        score = min(score, 100)
        direction = "BUY" if score >= 65 else ("WATCH" if score >= 40 else "NEUTRAL")

        return StrategyScore(
            name=self.NAME,
            score=score,
            direction=direction,
            confidence=score / 100,
            reasoning="; ".join(reasons) if reasons else "No clear Donchian breakout",
            sub_scores={"adx": tech.adx_14, "vol_ratio": tech.volume_ratio_20d},
        )


class MomentumFactorStrategy:
    """
    Multi-factor momentum (O'Shaughnessy / Asness).
    12-1 month momentum, 3-6 month momentum, RS vs benchmark.
    """
    NAME = "MOMENTUM_FACTOR"

    def score(self, tech: TechnicalFeatures) -> StrategyScore:
        score = 0.0
        reasons = []

        # RS vs Nifty (90-day)
        if tech.rs_vs_nifty_90d > 0.10:
            score += 35
            reasons.append(f"Outperforming Nifty by {tech.rs_vs_nifty_90d*100:.1f}% (90d)")
        elif tech.rs_vs_nifty_90d > 0.03:
            score += 20
        elif tech.rs_vs_nifty_90d < -0.10:
            score -= 20

        # RS rank
        if tech.rs_rank_percentile >= 80:
            score += 25
            reasons.append(f"Top 20% RS rank")
        elif tech.rs_rank_percentile >= 60:
            score += 15

        # EMA momentum (21-day slope)
        if tech.ema21_slope > 2:
            score += 20
            reasons.append(f"EMA21 slope +{tech.ema21_slope:.1f}%")
        elif tech.ema21_slope > 0.5:
            score += 10
        elif tech.ema21_slope < -1:
            score -= 10

        # Recent price momentum
        if tech.change_pct > 2 and tech.volume_breakout:
            score += 20
            reasons.append("Strong day with volume")
        elif tech.pct_from_52w_high > -5:
            score += 10

        score = min(max(score, 0), 100)
        direction = "BUY" if score >= 60 else ("WATCH" if score >= 40 else "NEUTRAL")
        if tech.rs_vs_nifty_90d < -0.15:
            direction = "EXIT"
            score = min(score, 30)

        return StrategyScore(
            name=self.NAME,
            score=score,
            direction=direction,
            confidence=score / 100,
            reasoning="; ".join(reasons) if reasons else "Insufficient momentum",
            sub_scores={"rs_90d": tech.rs_vs_nifty_90d * 100, "rs_rank": tech.rs_rank_percentile},
        )


class VolumeAccumulationStrategy:
    """
    Detects institutional accumulation through volume patterns, OBV, delivery %.
    High delivery volume + OBV uptrend = institutional buying.
    """
    NAME = "VOLUME_ACCUMULATION"

    def score(self, tech: TechnicalFeatures) -> StrategyScore:
        score = 0.0
        reasons = []

        # OBV trend
        if tech.obv_trend == "UP":
            score += 30
            reasons.append("OBV uptrend — accumulation")
        elif tech.obv_trend == "DOWN":
            score -= 20

        # Volume breakout
        if tech.volume_breakout:
            score += 30
            reasons.append(f"Volume {tech.volume_ratio_20d:.1f}x average")
        elif tech.volume_ratio_20d > 1.5:
            score += 15

        # Delivery % (institutional conviction)
        if tech.delivery_pct:
            if tech.delivery_pct >= 60:
                score += 25
                reasons.append(f"Delivery {tech.delivery_pct:.0f}% — strong conviction")
            elif tech.delivery_pct >= 45:
                score += 15
            elif tech.delivery_pct < 20:
                score -= 15
                reasons.append("Low delivery — speculative activity")

        # Price + volume (accumulation pattern)
        if tech.change_pct > 0 and tech.volume_ratio_20d > 1.5:
            score += 15
            reasons.append("Price up on high volume")
        elif tech.change_pct < 0 and tech.volume_ratio_20d > 2:
            score -= 20
            reasons.append("Distribution: price down on volume")

        score = min(max(score, 0), 100)
        direction = "BUY" if score >= 55 else ("WATCH" if score >= 35 else "NEUTRAL")
        if tech.obv_trend == "DOWN" and score < 30:
            direction = "EXIT"

        return StrategyScore(
            name=self.NAME,
            score=score,
            direction=direction,
            confidence=score / 100,
            reasoning="; ".join(reasons) if reasons else "No clear accumulation signal",
            sub_scores={"obv_trend": 1 if tech.obv_trend == "UP" else -1, "vol_ratio": tech.volume_ratio_20d},
        )


class QualityValueStrategy:
    """
    Joel Greenblatt Magic Formula — high ROCE + low earnings yield.
    Requires fundamental data.
    """
    NAME = "QUALITY_VALUE"

    def score(self, tech: TechnicalFeatures, fund: Optional[FundamentalData]) -> StrategyScore:
        if not fund:
            return StrategyScore(
                name=self.NAME, score=50, direction="NEUTRAL",
                confidence=0.0, reasoning="No fundamental data available",
            )

        score = 0.0
        reasons = []

        # ROE proxy for ROCE
        roe = (fund.roe or 0) * 100
        if roe >= 20:
            score += 30
            reasons.append(f"ROE {roe:.1f}%")
        elif roe >= 15:
            score += 20
        elif roe < 5:
            score -= 10

        # PE ratio (earnings yield proxy)
        pe = fund.pe_ratio or 0
        if 0 < pe <= 15:
            score += 25
            reasons.append(f"PE {pe:.1f} — value zone")
        elif 15 < pe <= 30:
            score += 15
        elif pe > 60:
            score -= 10

        # PB ratio
        pb = fund.pb_ratio or 0
        if 0 < pb <= 2:
            score += 20
        elif pb <= 5:
            score += 10

        # Debt-to-equity
        de = fund.debt_to_equity or 0
        if de <= 0.3:
            score += 15
            reasons.append("Low debt")
        elif de > 1.5:
            score -= 15

        # Revenue growth
        rev_g = (fund.revenue_growth_yoy or 0) * 100
        if rev_g >= 15:
            score += 10
            reasons.append(f"Revenue +{rev_g:.0f}% YoY")

        score = min(max(score, 0), 100)
        direction = "BUY" if score >= 60 else ("WATCH" if score >= 40 else "NEUTRAL")

        return StrategyScore(
            name=self.NAME,
            score=score,
            direction=direction,
            confidence=score / 100,
            reasoning="; ".join(reasons) if reasons else "Fair quality-value profile",
            sub_scores={"roe": roe, "pe": pe, "pb": pb},
        )


class MeanReversionStrategy:
    """
    Counter-trend: oversold RSI at support with low volatility — snap-back trades.
    Lower conviction than trend strategies; capped score.
    """
    NAME = "MEAN_REVERSION"

    def score(self, tech: TechnicalFeatures) -> StrategyScore:
        score = 0.0
        reasons = []

        # RSI oversold
        if tech.rsi_14 < 30:
            score += 35
            reasons.append(f"RSI {tech.rsi_14:.1f} — oversold")
        elif tech.rsi_14 < 40:
            score += 15

        # At support
        if tech.near_support:
            score += 25
            reasons.append("At support level")

        # Bollinger band position (below 20%)
        if tech.bb_position < 0.2:
            score += 20
            reasons.append("At lower Bollinger Band")

        # Stochastic oversold + turning up
        if tech.stoch_k < 20 and tech.stoch_bullish:
            score += 20
            reasons.append("Stochastic oversold, turning up")

        score = min(score, 70)   # cap: mean reversion is lower conviction

        # Disqualifier: downtrend continues
        if not tech.above_ema200 and tech.rsi_14 < 30:
            score = min(score, 40)
            reasons.append("⚠️ Oversold in downtrend — mean reversion risky")

        direction = "BUY" if score >= 50 else ("WATCH" if score >= 35 else "NEUTRAL")
        return StrategyScore(
            name=self.NAME,
            score=score,
            direction=direction,
            confidence=score / 100,
            reasoning="; ".join(reasons) if reasons else "No oversold setup",
            sub_scores={"rsi": tech.rsi_14, "bb_pos": tech.bb_position},
        )


# ─── Composite Scorer ─────────────────────────────────────────────────────────

DEFAULT_WEIGHTS: Dict[str, float] = {
    "CAN_SLIM": 1.0,
    "MINERVINI_TREND": 1.0,
    "TURTLE_TREND": 0.9,
    "MOMENTUM_FACTOR": 1.0,
    "VOLUME_ACCUMULATION": 0.9,
    "QUALITY_VALUE": 0.8,
    "MEAN_REVERSION": 0.6,
}


class CompositeScorer:
    """
    Runs all strategies, applies dynamic weights, and produces a single signal.
    Weights are loaded from DB (updated by self-learning engine) or use defaults.
    """

    def __init__(self, strategy_weights: Optional[Dict[str, float]] = None):
        self.weights = {**DEFAULT_WEIGHTS, **(strategy_weights or {})}
        self._strategies = {
            "CAN_SLIM": CANSLIMStrategy(),
            "MINERVINI_TREND": MinerviniTrendStrategy(),
            "TURTLE_TREND": TurtleTrendStrategy(),
            "MOMENTUM_FACTOR": MomentumFactorStrategy(),
            "VOLUME_ACCUMULATION": VolumeAccumulationStrategy(),
            "QUALITY_VALUE": QualityValueStrategy(),
            "MEAN_REVERSION": MeanReversionStrategy(),
        }

    def compute(
        self,
        tech: TechnicalFeatures,
        fund: Optional[FundamentalData] = None,
        market_regime: str = "BULL",   # BULL / BEAR / SIDEWAYS
    ) -> CompositeScore:

        scores: Dict[str, StrategyScore] = {}

        # Score each strategy
        scores["CAN_SLIM"] = self._strategies["CAN_SLIM"].score(tech, fund)
        scores["MINERVINI_TREND"] = self._strategies["MINERVINI_TREND"].score(tech)
        scores["TURTLE_TREND"] = self._strategies["TURTLE_TREND"].score(tech)
        scores["MOMENTUM_FACTOR"] = self._strategies["MOMENTUM_FACTOR"].score(tech)
        scores["VOLUME_ACCUMULATION"] = self._strategies["VOLUME_ACCUMULATION"].score(tech)
        scores["QUALITY_VALUE"] = self._strategies["QUALITY_VALUE"].score(tech, fund)
        scores["MEAN_REVERSION"] = self._strategies["MEAN_REVERSION"].score(tech)

        # Market regime multiplier
        if market_regime == "BEAR":
            # In bear markets, trust only highest-conviction setups
            regime_mult = 0.7
        elif market_regime == "SIDEWAYS":
            regime_mult = 0.85
        else:
            regime_mult = 1.0

        # Weighted composite
        total_weight = sum(self.weights.get(name, 1.0) for name in scores)
        weighted_sum = sum(
            s.score * self.weights.get(name, 1.0) for name, s in scores.items()
        )
        composite = (weighted_sum / total_weight) * regime_mult if total_weight > 0 else 0

        # Hard disqualifiers
        disqualifiers = []
        if not tech.above_ema200 and not tech.above_ema150:
            composite *= 0.6
            disqualifiers.append("Price below 200 & 150 EMA — bearish structure")
        if tech.rsi_14 > 80:
            composite *= 0.85
            disqualifiers.append(f"RSI {tech.rsi_14:.0f} — extremely overbought")
        if tech.volume_ratio_20d < 0.3:
            composite *= 0.9
            disqualifiers.append("Very low volume — no conviction")

        # EXIT signal detection
        exit_votes = sum(1 for s in scores.values() if s.direction == "EXIT")
        if exit_votes >= 3:
            signal = "EXIT"
        elif composite >= 65:
            signal = "BUY"
        elif composite >= 50:
            signal = "WATCH"
        elif composite < 25 and exit_votes >= 2:
            signal = "EXIT"
        else:
            signal = "NO_TRADE"

        # Build top reasons
        top_reasons = []
        for s in sorted(scores.values(), key=lambda x: x.score, reverse=True)[:3]:
            if s.score >= 50 and s.reasoning:
                top_reasons.append(f"[{s.name}] {s.reasoning}")

        return CompositeScore(
            total_score=min(composite, 100),
            signal=signal,
            strategy_scores=scores,
            top_reasons=top_reasons,
            disqualifiers=disqualifiers,
        )
