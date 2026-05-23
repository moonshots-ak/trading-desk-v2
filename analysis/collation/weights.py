from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Default strategy weights (0.0 – 1.0). Higher = more weight in collation score.
# The system auto-adjusts these once a strategy accumulates ≥10 resolved trades.
# Source of truth for live weights: ai/context/strategy_performance.json
STRATEGY_WEIGHTS: dict[str, float] = {
    "Opening Range Breakout (ORB)": 0.7,
    "VWAP Mean Reversion": 0.65,
    "VWAP Trend Follow": 0.65,
    "CPR Breakout": 0.7,
    "NR7 Volatility Breakout": 0.6,
    "Supertrend + ADX": 0.8,
    "EMA Crossover": 0.75,
    "Donchian Channel Breakout": 0.7,
    "Bollinger Band Squeeze": 0.65,
    "RSI Regime": 0.7,
    "MACD Trend Continuation": 0.75,
    "Gap and Go": 0.6,
    "OI + Price Breakout": 0.65,
    "Pairs Statistical Arb": 0.55,
    "Expiry Calendar Effect": 0.5,
    # ── Round 1 additions ────────────────────────────────────────────────────
    "RSI Divergence": 0.70,
    "Fibonacci Retracement": 0.65,
}

SIGNAL_SCORE: dict[str, float] = {
    "BUY": 1.0,
    "SELL": -1.0,
    "HOLD": 0.0,
    "NEUTRAL": 0.0,
}


def get_effective_weights() -> dict[str, float]:
    """
    Return the active strategy weights.

    Loads from ai/context/strategy_performance.json if it exists and contains
    a 'weights' key; falls back to the hardcoded STRATEGY_WEIGHTS otherwise.
    This means the system silently improves as trades accumulate.
    """
    perf_file = Path("ai/context/strategy_performance.json")
    if perf_file.exists():
        try:
            data: dict[str, Any] = json.loads(perf_file.read_text())
            dynamic: dict[str, float] = data.get("weights", {})
            if dynamic:
                # Merge: use dynamic value where available, default otherwise
                return {
                    name: dynamic.get(name, default)
                    for name, default in STRATEGY_WEIGHTS.items()
                }
        except Exception:
            pass
    return STRATEGY_WEIGHTS

