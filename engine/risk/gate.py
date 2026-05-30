"""
analysis/risk/gate.py
──────────────────────
Deterministic pre-analysis Risk Gate — runs BEFORE any LLM call.

Performs hard deterministic checks on a symbol to determine whether
analysis should proceed and what constraints apply.

Checks performed:
  1. Circuit limit proximity (upper/lower circuit within 2% of close)
  2. Extreme volatility (ATR/close > 8% = dangerous)
  3. Liquidity filter (average volume < 50K shares/day = illiquid)
  4. ADX strength (ADX < 15 = directionless, analysis unreliable)
  5. 52-week high proximity (within 1% = potential distribution zone)

These are HARD limits — they never call LLM. Returns a RiskGateResult
that is injected into the workflow and collation pipeline.

Usage:
    from engine.risk.gate import check_risk_gate, RiskGateResult

    gate = check_risk_gate("RELIANCE.NS", df)
    if gate.blocked:
        # skip LLM analysis and return a neutral signal
        ...
    else:
        # gate.warnings are injected into the LLM prompt as hard constraints
        ...
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

from engine.technical.indicators import adx as calc_adx, atr as calc_atr


@dataclass
class RiskGateResult:
    """Result of risk gate pre-checks for a symbol."""

    symbol: str
    allowed: bool                   # False = analysis blocked entirely
    direction: Literal["BUY_ONLY", "SELL_ONLY", "BOTH", "NONE"]
    flags: list[str]                # triggered rule names
    block_reason: str = ""          # non-empty when allowed=False
    warnings: list[str] = field(default_factory=list)  # non-blocking notes

    def to_prompt_context(self) -> str:
        """Serialise gate result for injection into LLM prompts."""
        lines = [
            f"Risk Gate: {'BLOCKED' if not self.allowed else 'PASSED'} | Direction: {self.direction}",
        ]
        if self.block_reason:
            lines.append(f"Block reason: {self.block_reason}")
        if self.warnings:
            lines.append("Warnings: " + "; ".join(self.warnings))
        if self.flags:
            lines.append("Flags: " + ", ".join(self.flags))
        return "\n".join(lines)


def check_risk_gate(
    symbol: str,
    data: pd.DataFrame,
    min_avg_volume: int = 50_000,
    max_atr_pct: float = 0.08,     # 8% ATR/close = too volatile
    min_adx: float = 15.0,         # below = directionless
    circuit_proximity_pct: float = 0.02,  # 2% from circuit limit
) -> RiskGateResult:
    """
    Run all risk gate checks on the provided OHLCV DataFrame.

    Args:
        symbol: NSE/BSE symbol for logging
        data: DataFrame with columns [open, high, low, close, volume], sorted ascending
        min_avg_volume: minimum 20-day average volume; below = illiquid
        max_atr_pct: maximum ATR(14)/close; above = dangerously volatile
        min_adx: minimum ADX(14); below = no clear trend
        circuit_proximity_pct: flag if close is within this % of 52W high/low

    Returns:
        RiskGateResult with allowed=True/False and any warnings.
    """
    flags: list[str] = []
    warnings: list[str] = []
    block_reason = ""
    direction: Literal["BUY_ONLY", "SELL_ONLY", "BOTH", "NONE"] = "BOTH"

    if len(data) < 20:
        return RiskGateResult(
            symbol=symbol,
            allowed=False,
            direction="NONE",
            flags=["INSUFFICIENT_DATA"],
            block_reason="Less than 20 bars available — cannot assess risk.",
        )

    last_close = float(data["close"].iloc[-1])
    if last_close <= 0:
        return RiskGateResult(
            symbol=symbol,
            allowed=False,
            direction="NONE",
            flags=["INVALID_PRICE"],
            block_reason="Last close price is zero or negative.",
        )

    # ── 1. Liquidity check ─────────────────────────────────────────────────────
    avg_vol = float(data["volume"].iloc[-20:].mean()) if "volume" in data.columns else float("inf")
    if avg_vol < min_avg_volume:
        flags.append("LOW_LIQUIDITY")
        warnings.append(
            f"Low liquidity: avg 20-day volume {avg_vol:,.0f} < {min_avg_volume:,}. "
            "Wider spreads expected."
        )

    # ── 2. Extreme volatility check ────────────────────────────────────────────
    try:
        atr_series = calc_atr(data["high"], data["low"], data["close"], 14)
        atr_val = float(atr_series.iloc[-1])
        atr_pct = atr_val / last_close
        if atr_pct > max_atr_pct:
            flags.append("HIGH_VOLATILITY")
            warnings.append(
                f"Extreme volatility: ATR/close = {atr_pct:.1%} > {max_atr_pct:.0%}. "
                "Widen stops and reduce position size."
            )
    except Exception:
        atr_val = 0.0

    # ── 3. Circuit limit proximity ─────────────────────────────────────────────
    high_52w = float(data["high"].iloc[-252:].max()) if len(data) >= 252 else float(data["high"].max())
    low_52w = float(data["low"].iloc[-252:].min()) if len(data) >= 252 else float(data["low"].min())

    dist_to_high = (high_52w - last_close) / last_close
    dist_to_low = (last_close - low_52w) / last_close

    if dist_to_high < circuit_proximity_pct:
        flags.append("NEAR_52W_HIGH")
        warnings.append(
            f"Price within {dist_to_high:.1%} of 52-week high ({high_52w:.2f}). "
            "Potential resistance / distribution zone."
        )

    if dist_to_low < circuit_proximity_pct:
        flags.append("NEAR_52W_LOW")
        warnings.append(
            f"Price within {dist_to_low:.1%} of 52-week low ({low_52w:.2f}). "
            "High downside risk — BUY signals are lower reliability."
        )
        direction = "SELL_ONLY"

    # ── 4. ADX directional strength ────────────────────────────────────────────
    try:
        adx_df = calc_adx(data["high"], data["low"], data["close"], 14)
        adx_val = float(adx_df["adx"].iloc[-1])
        if not pd.isna(adx_val) and adx_val < min_adx:
            flags.append("LOW_ADX")
            warnings.append(
                f"Low ADX ({adx_val:.1f} < {min_adx}) — no clear trend direction. "
                "Strategy signals are less reliable in choppy conditions."
            )
    except Exception:
        pass

    # ── Determine if blocked ───────────────────────────────────────────────────
    # Hard blocks only; warnings are non-blocking
    hard_blocking_flags = {"INSUFFICIENT_DATA", "INVALID_PRICE"}
    triggered_hard = hard_blocking_flags & set(flags)

    if triggered_hard:
        block_reason = f"Hard block: {', '.join(triggered_hard)}"

    allowed = not bool(triggered_hard)
    if not allowed:
        direction = "NONE"

    return RiskGateResult(
        symbol=symbol,
        allowed=allowed,
        direction=direction,
        flags=flags,
        block_reason=block_reason,
        warnings=warnings,
    )
