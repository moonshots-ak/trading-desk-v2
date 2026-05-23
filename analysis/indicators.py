"""
analysis/indicators.py
----------------------
Pure pandas/numpy implementations of all technical indicators used in the
strategy evaluators and technical analysis module.  No external TA library
is required — just pandas, numpy, and scipy (already in requirements).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# ── Trend ────────────────────────────────────────────────────────────────────

def ema(series: pd.Series, length: int) -> pd.Series:
    """Exponential Moving Average (Wilder-style span EMA)."""
    return series.ewm(span=length, adjust=False).mean()


def macd(
    series: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    """
    MACD indicator.
    Returns DataFrame with columns: ``macd``, ``signal``, ``histogram``.
    """
    ema_fast = ema(series, fast)
    ema_slow = ema(series, slow)
    macd_line = ema_fast - ema_slow
    signal_line = ema(macd_line, signal)
    return pd.DataFrame(
        {"macd": macd_line, "signal": signal_line, "histogram": macd_line - signal_line},
        index=series.index,
    )


def adx(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    length: int = 14,
) -> pd.DataFrame:
    """
    Average Directional Index (ADX) with +DI / -DI.
    Returns DataFrame with columns: ``adx``, ``plus_di``, ``minus_di``.
    """
    atr_vals = atr(high, low, close, length)

    up_move = high.diff()
    down_move = -low.diff()

    plus_dm = pd.Series(
        np.where((up_move > down_move) & (up_move > 0), up_move, 0.0),
        index=high.index,
        dtype=float,
    )
    minus_dm = pd.Series(
        np.where((down_move > up_move) & (down_move > 0), down_move, 0.0),
        index=high.index,
        dtype=float,
    )

    smoothed_plus = plus_dm.ewm(com=length - 1, min_periods=length).mean()
    smoothed_minus = minus_dm.ewm(com=length - 1, min_periods=length).mean()

    plus_di = 100 * smoothed_plus / atr_vals
    minus_di = 100 * smoothed_minus / atr_vals

    di_sum = plus_di + minus_di
    dx = 100 * (plus_di - minus_di).abs() / di_sum.replace(0, np.nan)
    adx_vals = dx.ewm(com=length - 1, min_periods=length).mean()

    return pd.DataFrame(
        {"adx": adx_vals, "plus_di": plus_di, "minus_di": minus_di},
        index=high.index,
    )


def supertrend(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    length: int = 10,
    multiplier: float = 3.0,
) -> pd.DataFrame:
    """
    Supertrend indicator.
    Returns DataFrame with columns:
      - ``supertrend``: the supertrend line value
      - ``direction``: 1 = bullish (price above), -1 = bearish (price below)
    """
    atr_vals = atr(high, low, close, length).values
    hl2 = ((high + low) / 2).values
    close_arr = close.values
    n = len(close_arr)

    upper_band = hl2 + multiplier * atr_vals
    lower_band = hl2 - multiplier * atr_vals

    final_upper = upper_band.copy()
    final_lower = lower_band.copy()

    for i in range(1, n):
        if np.isnan(final_upper[i - 1]):
            continue
        final_upper[i] = (
            upper_band[i]
            if (upper_band[i] < final_upper[i - 1] or close_arr[i - 1] > final_upper[i - 1])
            else final_upper[i - 1]
        )
        final_lower[i] = (
            lower_band[i]
            if (lower_band[i] > final_lower[i - 1] or close_arr[i - 1] < final_lower[i - 1])
            else final_lower[i - 1]
        )

    direction = np.full(n, np.nan)
    for i in range(1, n):
        if np.isnan(atr_vals[i]):
            continue
        if np.isnan(direction[i - 1]):
            direction[i] = 1.0
        elif direction[i - 1] == 1.0:
            direction[i] = -1.0 if close_arr[i] < final_lower[i] else 1.0
        else:
            direction[i] = 1.0 if close_arr[i] > final_upper[i] else -1.0

    st_line = np.where(direction == 1.0, final_lower, final_upper)

    return pd.DataFrame(
        {"supertrend": st_line, "direction": direction},
        index=close.index,
    )


# ── Momentum ─────────────────────────────────────────────────────────────────

def rsi(series: pd.Series, length: int = 14) -> pd.Series:
    """
    Relative Strength Index.
    Uses Wilder's smoothing (EWM with com = length - 1).
    """
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(com=length - 1, min_periods=length).mean()
    avg_loss = loss.ewm(com=length - 1, min_periods=length).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def stoch(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    k: int = 14,
    d: int = 3,
) -> pd.DataFrame:
    """
    Stochastic Oscillator.
    Returns DataFrame with columns: ``k``, ``d``.
    """
    low_k = low.rolling(k).min()
    high_k = high.rolling(k).max()
    denom = (high_k - low_k).replace(0, np.nan)
    stoch_k = 100 * (close - low_k) / denom
    stoch_d = stoch_k.rolling(d).mean()
    return pd.DataFrame({"k": stoch_k, "d": stoch_d}, index=close.index)


# ── Volatility ───────────────────────────────────────────────────────────────

def bbands(
    series: pd.Series,
    length: int = 20,
    std: float = 2.0,
) -> pd.DataFrame:
    """
    Bollinger Bands.
    Returns DataFrame with columns: ``upper``, ``mid``, ``lower``, ``bandwidth``.
    ``bandwidth`` = (upper - lower) / mid  (normalised width).
    """
    mid = series.rolling(length).mean()
    rolling_std = series.rolling(length).std(ddof=0)
    upper = mid + std * rolling_std
    lower = mid - std * rolling_std
    bandwidth = (upper - lower) / mid.replace(0, np.nan)
    return pd.DataFrame(
        {"upper": upper, "mid": mid, "lower": lower, "bandwidth": bandwidth},
        index=series.index,
    )


def atr(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    length: int = 14,
) -> pd.Series:
    """
    Average True Range (Wilder smoothing via EWM).
    """
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(com=length - 1, min_periods=length).mean()


# ── Volume / Price ────────────────────────────────────────────────────────────

def vwap(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    volume: pd.Series,
) -> pd.Series:
    """
    Volume Weighted Average Price.
    Cumulative VWAP over the entire supplied window.
    """
    typical_price = (high + low + close) / 3
    cum_vol = volume.cumsum().replace(0, np.nan)
    return (typical_price * volume).cumsum() / cum_vol
