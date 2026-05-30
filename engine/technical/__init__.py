from __future__ import annotations

from typing import Any

import pandas as pd
import structlog

from api.schemas import Signal
from engine.technical.indicators import atr, bbands, ema, macd, rsi, stoch
from engine.technical.multi_timeframe import compute_mtf_score, MTFResult  # re-export

logger = structlog.get_logger(__name__)


def compute_indicators(df: pd.DataFrame) -> dict[str, Any]:
    """
    Compute a standard set of technical indicators for a given OHLCV DataFrame.
    Returns a flat dictionary of indicator values (last bar only).
    """
    indicators: dict[str, Any] = {}

    try:
        # Trend
        indicators["ema_20"] = _last(ema(df["close"], length=20))
        indicators["ema_50"] = _last(ema(df["close"], length=50))
        indicators["ema_200"] = _last(ema(df["close"], length=200))

        # Momentum
        indicators["rsi_14"] = _last(rsi(df["close"], length=14))

        macd_df = macd(df["close"], fast=12, slow=26, signal=9)
        indicators["macd"] = _last(macd_df["macd"])
        indicators["macd_signal"] = _last(macd_df["signal"])

        # Volatility
        bb = bbands(df["close"], length=20, std=2.0)
        indicators["bb_upper"] = _last(bb["upper"])
        indicators["bb_lower"] = _last(bb["lower"])
        indicators["bb_mid"] = _last(bb["mid"])
        indicators["bb_bandwidth"] = _last(bb["bandwidth"])

        indicators["atr_14"] = _last(atr(df["high"], df["low"], df["close"], length=14))

        # Volume
        indicators["volume_sma_20"] = _last(df["volume"].rolling(20).mean())
        indicators["volume_ratio"] = (
            round(df["volume"].iloc[-1] / indicators["volume_sma_20"], 2)
            if indicators.get("volume_sma_20") else None
        )

        # Price reference
        indicators["close"] = round(df["close"].iloc[-1], 2)
        indicators["high_52w"] = round(df["high"].tail(252).max(), 2)
        indicators["low_52w"] = round(df["low"].tail(252).min(), 2)

        # Stochastic
        stoch_df = stoch(df["high"], df["low"], df["close"])
        indicators["stoch_k"] = _last(stoch_df["k"])
        indicators["stoch_d"] = _last(stoch_df["d"])

    except Exception as exc:
        logger.warning("technical.compute_indicators.error", error=str(exc))

    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in indicators.items() if v is not None}


async def summarize(symbol: str, indicators: dict[str, Any]) -> tuple[str, Signal]:
    """
    Use the LLM to produce a natural-language technical summary and overall signal.
    Returns (summary_text, signal).
    """
    from llm import complete_json
    from llm.prompts import TECHNICAL_ANALYSIS_SYSTEM
    import json

    prompt = (
        f"Analyse the following technical indicators for {symbol} and provide:\n"
        f"1. A concise technical summary (2–3 sentences)\n"
        f"2. An overall signal: BUY, SELL, HOLD, or NEUTRAL\n\n"
        f"Indicators:\n{json.dumps(indicators, indent=2)}\n\n"
        f"Return JSON: {{\"summary\": \"...\", \"signal\": \"BUY|SELL|HOLD|NEUTRAL\"}}"
    )

    try:
        response = await complete_json(prompt=prompt, system=TECHNICAL_ANALYSIS_SYSTEM)
        data = json.loads(response)
        signal: Signal = data.get("signal", "NEUTRAL")
        if signal not in ("BUY", "SELL", "HOLD", "NEUTRAL"):
            signal = "NEUTRAL"
        return data.get("summary", "Technical analysis complete."), signal
    except Exception as exc:
        logger.warning("technical.summarize.error", error=str(exc))
        return "Technical analysis summary unavailable.", "NEUTRAL"


def _last(series: pd.Series | None) -> float | None:
    if series is None or series.empty:
        return None
    val = series.iloc[-1]
    return float(val) if pd.notna(val) else None
