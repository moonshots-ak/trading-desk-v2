"""
analysis/risk/stop_loss.py
───────────────────────────
Multi-method stop-loss calculator for NSE/BSE equity positions.

Methods available (select the best fit for each trade setup):
  - structure   : below the most recent swing low (long) or above swing high (short)
  - atr         : entry ± ATR(14) × multiplier
  - support     : below the nearest confirmed support level
  - moving_avg  : below SMA20 (aggressive) / SMA50 (standard) / SMA200 (conservative)

Also provides:
  - recommended_stop()   : picks the best method automatically
  - trailing_stop()      : Hybrid R-multiple progression (fixed → breakeven → ATR → structure)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

from engine.technical.indicators import atr as calc_atr, ema as calc_ema


@dataclass
class StopLossResult:
    """Output of a stop-loss calculation."""

    method: Literal["structure", "atr", "support", "moving_avg", "recommended"]
    stop_price: float
    buffer_pct: float              # % buffer applied
    invalidation_note: str         # what price action would invalidate the thesis
    warnings: list[str] = field(default_factory=list)


@dataclass
class TrailingStopResult:
    """Current trailing stop level based on trade progress."""

    stage: Literal["initial", "breakeven", "atr_trail", "structure_trail"]
    stop_price: float
    note: str


# ── Stop-loss methods ──────────────────────────────────────────────────────────

def structure_stop(
    data: pd.DataFrame,
    direction: Literal["BUY", "SELL"] = "BUY",
    lookback: int = 20,
    buffer_large_cap: float = 0.005,   # 0.5% for large-caps
    buffer_mid_small: float = 0.010,   # 1.0% for mid/small-caps
    large_cap: bool = True,
) -> StopLossResult:
    """
    Structure-based stop: below recent swing low (long) / above swing high (short).

    Finds the most significant swing point in the last `lookback` bars.
    """
    window = data.iloc[-lookback:]
    buffer = buffer_large_cap if large_cap else buffer_mid_small

    if direction == "BUY":
        swing_price = float(window["low"].min())
        stop = round(swing_price * (1 - buffer), 2)
        note = f"Trade invalidated if daily close breaks below {stop:.2f} (swing low − {buffer*100:.1f}% buffer)."
    else:
        swing_price = float(window["high"].max())
        stop = round(swing_price * (1 + buffer), 2)
        note = f"Trade invalidated if daily close breaks above {stop:.2f} (swing high + {buffer*100:.1f}% buffer)."

    return StopLossResult(
        method="structure",
        stop_price=stop,
        buffer_pct=round(buffer * 100, 2),
        invalidation_note=note,
    )


def atr_stop(
    data: pd.DataFrame,
    entry: float,
    direction: Literal["BUY", "SELL"] = "BUY",
    multiplier: float = 2.0,        # 1.5 tight / 2.0 standard / 2.5 loose
) -> StopLossResult:
    """
    ATR-based stop: entry ± ATR(14) × multiplier.

    Adapts to the stock's natural volatility.
    """
    warnings: list[str] = []
    try:
        atr_series = calc_atr(data["high"], data["low"], data["close"], 14)
        atr_val = float(atr_series.iloc[-1])
    except Exception:
        atr_val = entry * 0.02
        warnings.append("ATR unavailable — using 2% of entry.")

    if pd.isna(atr_val) or atr_val <= 0:
        atr_val = entry * 0.02
        warnings.append("ATR is zero — using 2% of entry.")

    if direction == "BUY":
        stop = round(entry - atr_val * multiplier, 2)
    else:
        stop = round(entry + atr_val * multiplier, 2)

    buffer_pct = round(abs(entry - stop) / entry * 100, 2)

    return StopLossResult(
        method="atr",
        stop_price=stop,
        buffer_pct=buffer_pct,
        invalidation_note=f"Stop at {stop:.2f} = entry ± ATR(14) × {multiplier}.",
        warnings=warnings,
    )


def moving_avg_stop(
    data: pd.DataFrame,
    direction: Literal["BUY", "SELL"] = "BUY",
    ma_period: Literal[20, 50, 200] = 50,
    buffer_pct: float = 0.005,
) -> StopLossResult:
    """
    Moving-average-based stop: close below SMA20/50/200.

    Best for trend-following positions where the MA is clearly sloping.
    """
    try:
        ma = calc_ema(data["close"], ma_period)
        ma_val = float(ma.iloc[-1])
    except Exception:
        return StopLossResult(
            method="moving_avg",
            stop_price=0.0,
            buffer_pct=0.0,
            invalidation_note="MA calculation failed.",
            warnings=["Moving average calculation failed."],
        )

    if direction == "BUY":
        stop = round(ma_val * (1 - buffer_pct), 2)
    else:
        stop = round(ma_val * (1 + buffer_pct), 2)

    return StopLossResult(
        method="moving_avg",
        stop_price=stop,
        buffer_pct=round(buffer_pct * 100, 2),
        invalidation_note=f"Stop at EMA{ma_period} = {ma_val:.2f} ± {buffer_pct*100:.1f}% buffer.",
    )


def recommended_stop(
    data: pd.DataFrame,
    entry: float,
    direction: Literal["BUY", "SELL"] = "BUY",
    large_cap: bool = True,
) -> StopLossResult:
    """
    Auto-select the best stop method.

    Selection logic:
    - If price is near a clear recent swing (structure stop distance < 3×ATR) → structure
    - Otherwise → ATR-based (with ADX-scaled multiplier)

    The tighter of the two is always discarded to avoid noise-stops.
    """
    struct = structure_stop(data, direction=direction, lookback=30, large_cap=large_cap)
    atr_s = atr_stop(data, entry, direction=direction, multiplier=2.0)

    # Prefer the stop that is closer (tighter) but still at least 1×ATR away
    try:
        atr_series = calc_atr(data["high"], data["low"], data["close"], 14)
        atr_val = float(atr_series.iloc[-1])
    except Exception:
        atr_val = entry * 0.02

    struct_dist = abs(entry - struct.stop_price)
    atr_dist = abs(entry - atr_s.stop_price)

    # Must be at least 1× ATR away from entry to avoid noise stops
    if struct_dist >= atr_val and struct_dist <= atr_dist * 1.5:
        chosen = struct
    else:
        chosen = atr_s

    return StopLossResult(
        method="recommended",
        stop_price=chosen.stop_price,
        buffer_pct=chosen.buffer_pct,
        invalidation_note=chosen.invalidation_note,
        warnings=chosen.warnings,
    )


# ── Trailing stop ──────────────────────────────────────────────────────────────

def trailing_stop(
    data: pd.DataFrame,
    entry: float,
    initial_stop: float,
    current_price: float,
    direction: Literal["BUY", "SELL"] = "BUY",
) -> TrailingStopResult:
    """
    Hybrid trailing stop using the R-multiple progression:

      0–1R  → fixed initial stop (no trail)
      1R    → move to breakeven (entry price)
      2R    → ATR trail: highest close − ATR(14) × 1.5
      3R+   → structure trail: below most recent higher low
    """
    try:
        atr_series = calc_atr(data["high"], data["low"], data["close"], 14)
        atr_val = float(atr_series.iloc[-1])
    except Exception:
        atr_val = abs(entry - initial_stop)

    risk_1r = abs(entry - initial_stop)
    profit = (current_price - entry) if direction == "BUY" else (entry - current_price)
    r_multiples = profit / risk_1r if risk_1r > 0 else 0.0

    if r_multiples < 1.0:
        return TrailingStopResult(
            stage="initial",
            stop_price=round(initial_stop, 2),
            note=f"Profit < 1R ({r_multiples:.1f}R) — holding initial stop {initial_stop:.2f}.",
        )

    if r_multiples < 2.0:
        return TrailingStopResult(
            stage="breakeven",
            stop_price=round(entry, 2),
            note=f"Profit ≥ 1R ({r_multiples:.1f}R) — moved stop to breakeven {entry:.2f}.",
        )

    if r_multiples < 3.0:
        if direction == "BUY":
            highest_close = float(data["close"].iloc[-20:].max())
            atr_trail = round(highest_close - atr_val * 1.5, 2)
        else:
            lowest_close = float(data["close"].iloc[-20:].min())
            atr_trail = round(lowest_close + atr_val * 1.5, 2)
        return TrailingStopResult(
            stage="atr_trail",
            stop_price=atr_trail,
            note=f"Profit ≥ 2R ({r_multiples:.1f}R) — ATR trail at {atr_trail:.2f}.",
        )

    # 3R+ → structure trail: below most recent swing low (for longs)
    window20 = data.iloc[-20:]
    if direction == "BUY":
        swing_low = float(window20["low"].min())
        struct_trail = round(swing_low * 0.995, 2)
    else:
        swing_high = float(window20["high"].max())
        struct_trail = round(swing_high * 1.005, 2)

    return TrailingStopResult(
        stage="structure_trail",
        stop_price=struct_trail,
        note=f"Profit ≥ 3R ({r_multiples:.1f}R) — structure trail at {struct_trail:.2f}.",
    )
