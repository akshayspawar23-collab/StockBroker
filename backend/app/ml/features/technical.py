"""
Technical indicator feature engineering.
Every indicator is a pure function: (DataFrame) → float | bool.
Used by strategy scorers and the ML feature pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd


# ─── Helpers ─────────────────────────────────────────────────────────────────

def _safe_last(series: pd.Series) -> Optional[float]:
    if series is None or series.empty:
        return None
    val = series.iloc[-1]
    return float(val) if pd.notna(val) else None


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def sma(series: pd.Series, period: int) -> pd.Series:
    return series.rolling(window=period).mean()


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.rolling(period).mean()


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = (-delta.clip(upper=0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def macd(close: pd.Series, fast=12, slow=26, signal=9):
    fast_ema = ema(close, fast)
    slow_ema = ema(close, slow)
    macd_line = fast_ema - slow_ema
    signal_line = ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def bollinger_bands(close: pd.Series, period=20, std_dev=2):
    mid = sma(close, period)
    std = close.rolling(period).std()
    upper = mid + std_dev * std
    lower = mid - std_dev * std
    return upper, mid, lower


def stochastic(df: pd.DataFrame, k_period=14, d_period=3):
    low_min = df["low"].rolling(k_period).min()
    high_max = df["high"].rolling(k_period).max()
    k = 100 * (df["close"] - low_min) / (high_max - low_min + 1e-10)
    d = k.rolling(d_period).mean()
    return k, d


def adx(df: pd.DataFrame, period=14) -> pd.Series:
    """Average Directional Index — trend strength."""
    high, low, close = df["high"], df["low"], df["close"]
    prev_high = high.shift(1)
    prev_low = low.shift(1)

    plus_dm = np.where(
        (high - prev_high > prev_low - low) & (high - prev_high > 0),
        high - prev_high,
        0,
    )
    minus_dm = np.where(
        (prev_low - low > high - prev_high) & (prev_low - low > 0),
        prev_low - low,
        0,
    )

    tr_series = atr(df, 1)
    plus_di = 100 * pd.Series(plus_dm, index=df.index).rolling(period).mean() / (tr_series.rolling(period).mean() + 1e-10)
    minus_di = 100 * pd.Series(minus_dm, index=df.index).rolling(period).mean() / (tr_series.rolling(period).mean() + 1e-10)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di + 1e-10)
    return dx.rolling(period).mean()


def obv(df: pd.DataFrame) -> pd.Series:
    direction = np.sign(df["close"].diff()).fillna(0)
    return (direction * df["volume"]).cumsum()


def vwap(df: pd.DataFrame) -> pd.Series:
    tp = (df["high"] + df["low"] + df["close"]) / 3
    cum_tp_vol = (tp * df["volume"]).cumsum()
    cum_vol = df["volume"].cumsum()
    return cum_tp_vol / cum_vol


def volume_ratio(df: pd.DataFrame, period=20) -> pd.Series:
    """Current volume / average volume over period."""
    avg_vol = df["volume"].rolling(period).mean()
    return df["volume"] / avg_vol.replace(0, np.nan)


def relative_strength(close: pd.Series, benchmark_close: pd.Series, period=90) -> float:
    """
    Stock return vs benchmark return over `period` days.
    Positive = outperforming, negative = underperforming.
    """
    if len(close) < period or len(benchmark_close) < period:
        return 0.0
    stock_ret = (close.iloc[-1] / close.iloc[-period]) - 1
    bench_ret = (benchmark_close.iloc[-1] / benchmark_close.iloc[-period]) - 1
    return float(stock_ret - bench_ret)


def distance_from_52w_high(close: pd.Series) -> float:
    high_52w = close.rolling(252).max().iloc[-1]
    if pd.isna(high_52w) or high_52w == 0:
        return 0.0
    return float((close.iloc[-1] - high_52w) / high_52w * 100)


def is_above_all_emas(close: pd.Series, periods=(21, 50, 150, 200)) -> bool:
    """Mark Minervini Trend Template: price above 21/50/150/200 EMA."""
    last = close.iloc[-1]
    for p in periods:
        if len(close) < p:
            return False
        if last <= ema(close, p).iloc[-1]:
            return False
    return True


def ema_slope_pct(close: pd.Series, period: int, lookback: int = 5) -> float:
    """% change in EMA over `lookback` bars — measures trend direction."""
    e = ema(close, period)
    if len(e) < lookback + 1:
        return 0.0
    old = e.iloc[-(lookback + 1)]
    return float((e.iloc[-1] - old) / (old + 1e-10) * 100)


# ─── Composite Feature Struct ─────────────────────────────────────────────────

@dataclass
class TechnicalFeatures:
    """All technical features for a single stock, used as ML input."""

    # Price context
    close: float
    prev_close: float
    change_pct: float
    high_52w: float
    low_52w: float
    pct_from_52w_high: float
    pct_from_52w_low: float

    # Trend
    above_ema21: bool
    above_ema50: bool
    above_ema150: bool
    above_ema200: bool
    all_emas_aligned: bool           # 21 > 50 > 150 > 200
    ema21_slope: float
    ema50_slope: float
    adx_14: float
    trend_strength: str              # STRONG / MODERATE / WEAK / NO_TREND

    # Momentum
    rsi_14: float
    rsi_overbought: bool             # > 70
    rsi_oversold: bool               # < 30
    macd_bullish: bool               # macd > signal
    macd_histogram: float
    stoch_k: float
    stoch_d: float
    stoch_bullish: bool

    # Volatility
    atr_14: float
    atr_pct: float                   # ATR as % of price
    bb_width: float                  # (upper-lower)/mid
    bb_position: float               # where price is within bands 0–1

    # Volume
    volume_ratio_20d: float
    volume_breakout: bool            # ratio > 2.0
    obv_trend: str                   # UP / DOWN / FLAT
    delivery_pct: Optional[float]

    # Support / Resistance
    support: float
    resistance: float
    near_support: bool               # within 2% of support
    near_resistance: bool            # within 2% of resistance

    # Relative Strength
    rs_vs_nifty_90d: float
    rs_rank_percentile: float        # 0–100 among universe


def compute_technical_features(
    df: pd.DataFrame,
    nifty_close: Optional[pd.Series] = None,
    delivery_pct: Optional[float] = None,
    rs_rank_percentile: float = 50.0,
) -> TechnicalFeatures:
    """
    Compute all technical features from an OHLCV DataFrame.
    df must have columns: open, high, low, close, volume
    index must be datetime.
    """
    close = df["close"]
    n = len(close)

    # Basic
    last_close = float(close.iloc[-1])
    prev = float(close.iloc[-2]) if n > 1 else last_close
    change_pct = (last_close - prev) / (prev + 1e-10) * 100

    # 52-week
    h52 = float(close.rolling(252).max().iloc[-1]) if n >= 252 else float(close.max())
    l52 = float(close.rolling(252).min().iloc[-1]) if n >= 252 else float(close.min())
    pct_from_h52 = (last_close - h52) / (h52 + 1e-10) * 100
    pct_from_l52 = (last_close - l52) / (l52 + 1e-10) * 100

    # EMAs
    e21 = ema(close, 21)
    e50 = ema(close, 50)
    e150 = ema(close, 150)
    e200 = ema(close, 200)

    above_e21 = last_close > e21.iloc[-1] if n >= 21 else False
    above_e50 = last_close > e50.iloc[-1] if n >= 50 else False
    above_e150 = last_close > e150.iloc[-1] if n >= 150 else False
    above_e200 = last_close > e200.iloc[-1] if n >= 200 else False
    emas_aligned = (
        n >= 200
        and e21.iloc[-1] > e50.iloc[-1]
        and e50.iloc[-1] > e150.iloc[-1]
        and e150.iloc[-1] > e200.iloc[-1]
    )

    # ADX
    adx_val = float(_safe_last(adx(df, 14)) or 0)
    if adx_val >= 30:
        trend_str = "STRONG"
    elif adx_val >= 20:
        trend_str = "MODERATE"
    elif adx_val >= 15:
        trend_str = "WEAK"
    else:
        trend_str = "NO_TREND"

    # RSI
    rsi_val = float(_safe_last(rsi(close, 14)) or 50)

    # MACD
    macd_line, sig_line, histogram = macd(close)
    macd_bull = bool(macd_line.iloc[-1] > sig_line.iloc[-1]) if n >= 26 else False
    hist_val = float(histogram.iloc[-1]) if n >= 26 else 0.0

    # Stochastic
    stk, std = stochastic(df)
    stk_val = float(stk.iloc[-1]) if n >= 14 else 50.0
    std_val = float(std.iloc[-1]) if n >= 17 else 50.0
    stoch_bull = bool(stk_val > std_val and stk_val > 20)

    # ATR
    atr_val = float(_safe_last(atr(df, 14)) or 0)
    atr_pct_val = atr_val / (last_close + 1e-10) * 100

    # Bollinger Bands
    bb_upper, bb_mid, bb_lower = bollinger_bands(close)
    bb_w = float((bb_upper.iloc[-1] - bb_lower.iloc[-1]) / (bb_mid.iloc[-1] + 1e-10)) if n >= 20 else 0.0
    bb_range = bb_upper.iloc[-1] - bb_lower.iloc[-1]
    bb_pos = float((last_close - bb_lower.iloc[-1]) / (bb_range + 1e-10)) if n >= 20 else 0.5

    # Volume
    vol_ratio = float(_safe_last(volume_ratio(df, 20)) or 1.0)
    vol_breakout = vol_ratio > 2.0

    # OBV trend
    obv_series = obv(df)
    obv_slope = float(ema(obv_series, 5).iloc[-1] - ema(obv_series, 20).iloc[-1]) if n >= 20 else 0.0
    obv_trend_str = "UP" if obv_slope > 0 else ("DOWN" if obv_slope < 0 else "FLAT")

    # Support / Resistance (pivot-based, last 50 bars)
    window = df.tail(50)
    support_val = float(window["low"].min())
    resistance_val = float(window["high"].max())
    near_sup = abs(last_close - support_val) / (last_close + 1e-10) * 100 < 2.0
    near_res = abs(last_close - resistance_val) / (last_close + 1e-10) * 100 < 2.0

    # Relative strength
    rs_vs_nifty = 0.0
    if nifty_close is not None and len(nifty_close) >= 90:
        rs_vs_nifty = relative_strength(close, nifty_close, 90)

    return TechnicalFeatures(
        close=last_close,
        prev_close=prev,
        change_pct=change_pct,
        high_52w=h52,
        low_52w=l52,
        pct_from_52w_high=pct_from_h52,
        pct_from_52w_low=pct_from_l52,
        above_ema21=above_e21,
        above_ema50=above_e50,
        above_ema150=above_e150,
        above_ema200=above_e200,
        all_emas_aligned=emas_aligned,
        ema21_slope=ema_slope_pct(close, 21),
        ema50_slope=ema_slope_pct(close, 50),
        adx_14=adx_val,
        trend_strength=trend_str,
        rsi_14=rsi_val,
        rsi_overbought=rsi_val > 70,
        rsi_oversold=rsi_val < 30,
        macd_bullish=macd_bull,
        macd_histogram=hist_val,
        stoch_k=stk_val,
        stoch_d=std_val,
        stoch_bullish=stoch_bull,
        atr_14=atr_val,
        atr_pct=atr_pct_val,
        bb_width=bb_w,
        bb_position=bb_pos,
        volume_ratio_20d=vol_ratio,
        volume_breakout=vol_breakout,
        obv_trend=obv_trend_str,
        delivery_pct=delivery_pct,
        support=support_val,
        resistance=resistance_val,
        near_support=near_sup,
        near_resistance=near_res,
        rs_vs_nifty_90d=rs_vs_nifty,
        rs_rank_percentile=rs_rank_percentile,
    )
