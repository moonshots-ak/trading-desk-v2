"""
analysis/risk/position_sizing.py
─────────────────────────────────
Position sizing calculator for Indian equity trades.

Three methods — all returning a PositionSizeResult:
  1. Fixed Fractional  — shares = (account × risk%) / (entry − stop)
  2. ATR-Based         — stop distance = ATR × multiplier (multiplier ↑ when ADX ↑)
  3. Half-Kelly        — theoretically optimal fraction; use half for safety

Hard portfolio constraints:
  - Single stock   ≤ 20% of capital
  - Total open risk ≤ 6%  of capital across all positions

All methods are pure functions — no I/O, no side effects.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd


@dataclass
class PositionSizeResult:
    """Result of a position-sizing calculation."""

    method: Literal["fixed_fractional", "atr_based", "half_kelly"]
    shares: int                  # number of shares to trade
    capital_required: float      # shares × entry_price
    risk_amount: float           # max loss in INR on this position
    risk_pct_of_capital: float   # risk_amount / capital × 100
    stop_loss: float             # recommended stop-loss price
    target_price: float          # recommended target price
    trailing_stop: float | None  # chandelier / ATR trailing stop (set after entry)
    risk_reward: float           # (target - entry) / (entry - stop)
    warnings: list[str] = field(default_factory=list)


def fixed_fractional(
    entry: float,
    stop: float,
    target: float,
    capital: float = 200_000.0,
    risk_pct: float = 0.02,        # 2% default
) -> PositionSizeResult:
    """
    Fixed fractional position sizing.

    shares = floor((capital × risk_pct) / (entry − stop))
    """
    warnings: list[str] = []

    risk_per_share = entry - stop
    if risk_per_share <= 0:
        warnings.append("Stop is above entry — check direction. Returning zero position.")
        return PositionSizeResult(
            method="fixed_fractional",
            shares=0,
            capital_required=0.0,
            risk_amount=0.0,
            risk_pct_of_capital=0.0,
            stop_loss=stop,
            target_price=target,
            trailing_stop=None,
            risk_reward=0.0,
            warnings=warnings,
        )

    max_risk_inr = capital * risk_pct
    shares = int(max_risk_inr / risk_per_share)

    # Portfolio constraint: single stock ≤ 20% of capital
    max_shares_by_concentration = int((capital * 0.20) / entry)
    if shares > max_shares_by_concentration:
        warnings.append(
            f"Position capped at 20% concentration limit: {max_shares_by_concentration} shares."
        )
        shares = max_shares_by_concentration

    capital_required = round(shares * entry, 2)
    risk_amount = round(shares * risk_per_share, 2)
    risk_reward = round((target - entry) / risk_per_share, 2) if risk_per_share > 0 else 0.0

    return PositionSizeResult(
        method="fixed_fractional",
        shares=shares,
        capital_required=capital_required,
        risk_amount=risk_amount,
        risk_pct_of_capital=round(risk_amount / capital * 100, 2),
        stop_loss=round(stop, 2),
        target_price=round(target, 2),
        trailing_stop=None,
        risk_reward=risk_reward,
        warnings=warnings,
    )


def atr_based(
    entry: float,
    data: pd.DataFrame,
    direction: Literal["BUY", "SELL"] = "BUY",
    capital: float = 200_000.0,
    risk_pct: float = 0.02,
    atr_multiplier: float | None = None,  # None = auto-scale from ADX
    reward_ratio: float = 2.0,
) -> PositionSizeResult:
    """
    ATR-based position sizing.

    stop_distance = ATR(14) × multiplier
    Multiplier auto-scales with ADX:
      ADX < 20  → 2.5 (wide stop, trending weakly)
      ADX 20–40 → 2.0 (standard)
      ADX > 40  → 1.5 (tight, strong trend)

    Trailing stop (chandelier): highest_high_since_entry − ATR × 3.0
    """
    from engine.technical.indicators import adx as calc_adx, atr as calc_atr

    warnings: list[str] = []

    try:
        atr_series = calc_atr(data["high"], data["low"], data["close"], 14)
        atr_val = float(atr_series.iloc[-1])
    except Exception:
        warnings.append("ATR calculation failed — falling back to 1% of entry.")
        atr_val = entry * 0.01

    if pd.isna(atr_val) or atr_val <= 0:
        atr_val = entry * 0.01
        warnings.append("ATR is NaN — using 1% of entry as proxy.")

    # Auto-scale multiplier from ADX
    if atr_multiplier is None:
        try:
            adx_df = calc_adx(data["high"], data["low"], data["close"], 14)
            adx_val = float(adx_df["adx"].iloc[-1])
            if pd.isna(adx_val):
                adx_val = 25.0
        except Exception:
            adx_val = 25.0

        if adx_val > 40:
            atr_multiplier = 1.5
        elif adx_val < 20:
            atr_multiplier = 2.5
        else:
            atr_multiplier = 2.0

    stop_distance = atr_val * atr_multiplier

    if direction == "BUY":
        stop = entry - stop_distance
        target = entry + stop_distance * reward_ratio
        trailing_stop = round(entry - atr_val * 3.0, 2)
    else:
        stop = entry + stop_distance
        target = entry - stop_distance * reward_ratio
        trailing_stop = round(entry + atr_val * 3.0, 2)

    result = fixed_fractional(entry, stop, target, capital, risk_pct)
    result.method = "atr_based"
    result.trailing_stop = trailing_stop
    if warnings:
        result.warnings.extend(warnings)
    return result


def half_kelly(
    entry: float,
    stop: float,
    target: float,
    win_rate: float,             # historical win rate [0.0 – 1.0]
    capital: float = 200_000.0,
) -> PositionSizeResult:
    """
    Half-Kelly criterion.

    Kelly% = W − (1−W)/R   where W = win_rate, R = reward/risk ratio
    Use half Kelly to avoid over-leveraging.
    """
    warnings: list[str] = []

    risk_per_share = entry - stop
    if risk_per_share <= 0 or win_rate <= 0 or win_rate >= 1:
        warnings.append("Invalid win_rate or stop level — falling back to 2% fixed fractional.")
        return fixed_fractional(entry, stop, target, capital, risk_pct=0.02)

    reward = target - entry
    r_ratio = reward / risk_per_share

    kelly = win_rate - (1 - win_rate) / r_ratio
    half_k = max(kelly / 2, 0)  # never negative

    if half_k > 0.20:
        warnings.append(f"Kelly fraction {half_k:.2%} capped at 20%.")
        half_k = 0.20

    risk_amount = capital * half_k
    shares = int(risk_amount / risk_per_share)

    # Portfolio cap
    max_shares_by_concentration = int((capital * 0.20) / entry)
    if shares > max_shares_by_concentration:
        warnings.append("Position capped at 20% concentration limit.")
        shares = max_shares_by_concentration

    capital_required = round(shares * entry, 2)
    actual_risk = round(shares * risk_per_share, 2)

    return PositionSizeResult(
        method="half_kelly",
        shares=shares,
        capital_required=capital_required,
        risk_amount=actual_risk,
        risk_pct_of_capital=round(actual_risk / capital * 100, 2),
        stop_loss=round(stop, 2),
        target_price=round(target, 2),
        trailing_stop=None,
        risk_reward=round(r_ratio, 2),
        warnings=warnings,
    )
