"""
engine/technical/multi_timeframe.py
────────────────────────────────────
Multi-Timeframe Confluence Scoring using the 3-Screen Method.

Three screens:
  Screen 1: Weekly  — sets the primary trend bias
  Screen 2: Daily   — identifies the specific setup pattern
  Screen 3: 4H/1H   — timing (approximated from daily/intraday data)

Confluence scoring (0–6 points):
  +1 Weekly trend agrees with trade direction
  +1 Daily shows valid setup pattern
  +1 RSI supports on daily timeframe
  +1 MACD supports on daily timeframe
  +1 Key S/R level provides clear stop or target
  +1 Volume confirms the move

Score interpretation:
  5–6 = Strong setup — full position size
  4   = Good setup — full position size
  3   = Marginal — half position size
  0–2 = Weak/No setup — skip

Usage:
    from engine.technical import compute_mtf_score, MTFResult

    result = await compute_mtf_score("RELIANCE.NS", "BUY")
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd
import structlog

from engine.technical.indicators import ema as calc_ema, macd as calc_macd, rsi as calc_rsi

logger = structlog.get_logger(__name__)


@dataclass
class MTFResult:
    """Multi-timeframe confluence scoring result."""
    symbol: str
    direction: str                  # BUY | SELL | HOLD | NEUTRAL
    mtf_score: int                  # 0–6
    position_size_recommendation: str  # "FULL" | "HALF" | "SKIP"
    weekly_bias: str                # "BULLISH" | "BEARISH" | "NEUTRAL"
    daily_setup: str                # "VALID" | "NONE" | "COUNTER_TREND"
    score_breakdown: dict[str, int] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


async def compute_mtf_score(symbol: str, direction: str) -> MTFResult:
    """
    Compute the multi-timeframe confluence score for a symbol.

    Fetches weekly and daily OHLCV data via the data provider.
    Returns MTFResult with score 0–6.
    """
    from data.providers import get_provider

    provider = get_provider()
    breakdown: dict[str, int] = {}
    notes: list[str] = []

    # ── Fetch weekly and daily data ────────────────────────────────────────────
    try:
        df_weekly = await provider.get_ohlcv(symbol=symbol, interval="1wk", period="2y")
    except Exception as exc:
        logger.debug("mtf.weekly_fetch_failed", symbol=symbol, error=str(exc))
        df_weekly = pd.DataFrame()

    try:
        df_daily = await provider.get_ohlcv(symbol=symbol, interval="1d", period="1y")
    except Exception as exc:
        logger.debug("mtf.daily_fetch_failed", symbol=symbol, error=str(exc))
        df_daily = pd.DataFrame()

    if df_daily.empty:
        return MTFResult(
            symbol=symbol,
            direction=direction,
            mtf_score=0,
            position_size_recommendation="SKIP",
            weekly_bias="NEUTRAL",
            daily_setup="NONE",
            notes=["Insufficient daily data for MTF analysis."],
        )

    # ── Screen 1: Weekly trend ─────────────────────────────────────────────────
    weekly_bias = "NEUTRAL"
    weekly_score = 0

    if not df_weekly.empty and len(df_weekly) >= 20:
        try:
            weekly_ema20 = calc_ema(df_weekly["close"], 20)
            weekly_rsi = calc_rsi(df_weekly["close"], 14)
            last_weekly_close = float(df_weekly["close"].iloc[-1])
            last_weekly_ema = float(weekly_ema20.iloc[-1])
            last_weekly_rsi = float(weekly_rsi.iloc[-1])

            if last_weekly_close > last_weekly_ema and last_weekly_rsi > 50:
                weekly_bias = "BULLISH"
            elif last_weekly_close < last_weekly_ema and last_weekly_rsi < 50:
                weekly_bias = "BEARISH"

            if (direction == "BUY" and weekly_bias == "BULLISH") or \
               (direction == "SELL" and weekly_bias == "BEARISH"):
                weekly_score = 1
                notes.append(f"Weekly trend {weekly_bias} confirms {direction} bias.")
            elif weekly_bias != "NEUTRAL":
                notes.append(f"Weekly trend {weekly_bias} is counter to {direction} direction.")
        except Exception:
            pass
    else:
        # Approximate weekly from daily data
        if len(df_daily) >= 30:
            try:
                weekly_approx = calc_ema(df_daily["close"], 50)
                last_close = float(df_daily["close"].iloc[-1])
                last_ema50 = float(weekly_approx.iloc[-1])
                weekly_bias = "BULLISH" if last_close > last_ema50 else "BEARISH"
                if (direction == "BUY" and weekly_bias == "BULLISH") or \
                   (direction == "SELL" and weekly_bias == "BEARISH"):
                    weekly_score = 1
                    notes.append(f"EMA50 proxy weekly bias: {weekly_bias} confirms {direction}.")
            except Exception:
                pass

    breakdown["weekly_trend"] = weekly_score

    # ── Screen 2: Daily setup ──────────────────────────────────────────────────
    daily_setup = "NONE"
    daily_score = 0

    if len(df_daily) >= 30:
        try:
            daily_ema20 = calc_ema(df_daily["close"], 20)
            daily_ema50 = calc_ema(df_daily["close"], 50)
            last_close = float(df_daily["close"].iloc[-1])
            ema20_val = float(daily_ema20.iloc[-1])
            ema50_val = float(daily_ema50.iloc[-1])

            # Valid setup = pullback to EMA in correct direction
            if direction == "BUY" and ema20_val > ema50_val:
                # Check if price is near EMA20 (pullback)
                dist_to_ema20 = abs(last_close - ema20_val) / ema20_val
                if dist_to_ema20 < 0.02:
                    daily_setup = "VALID"
                    daily_score = 1
                    notes.append("Daily pullback to EMA20 in uptrend — valid BUY setup.")
                elif last_close > ema20_val:
                    daily_setup = "VALID"
                    daily_score = 1
                    notes.append("Daily: price above EMA20 in uptrend — valid continuation.")
            elif direction == "SELL" and ema20_val < ema50_val:
                if last_close < ema20_val:
                    daily_setup = "VALID"
                    daily_score = 1
                    notes.append("Daily: price below EMA20 in downtrend — valid SELL setup.")
            else:
                daily_setup = "COUNTER_TREND"
                notes.append("Daily trend conflicts with signal direction.")
        except Exception:
            pass

    breakdown["daily_setup"] = daily_score

    # ── Daily RSI support ──────────────────────────────────────────────────────
    rsi_score = 0
    try:
        daily_rsi = calc_rsi(df_daily["close"], 14)
        rsi_val = float(daily_rsi.iloc[-1])
        if direction == "BUY" and rsi_val < 60:
            rsi_score = 1
            notes.append(f"RSI {rsi_val:.1f} below 60 — room to run on BUY.")
        elif direction == "SELL" and rsi_val > 40:
            rsi_score = 1
            notes.append(f"RSI {rsi_val:.1f} above 40 — room to fall on SELL.")
    except Exception:
        pass
    breakdown["rsi_daily"] = rsi_score

    # ── Daily MACD support ────────────────────────────────────────────────────
    macd_score = 0
    try:
        macd_df = calc_macd(df_daily["close"])
        macd_hist = float(macd_df["histogram"].iloc[-1])
        macd_line = float(macd_df["macd"].iloc[-1])
        signal_line = float(macd_df["signal"].iloc[-1])
        if direction == "BUY" and macd_line > signal_line and macd_hist > 0:
            macd_score = 1
            notes.append("MACD bullish crossover confirms BUY.")
        elif direction == "SELL" and macd_line < signal_line and macd_hist < 0:
            macd_score = 1
            notes.append("MACD bearish crossover confirms SELL.")
    except Exception:
        pass
    breakdown["macd_daily"] = macd_score

    # ── Key S/R level ─────────────────────────────────────────────────────────
    sr_score = 0
    try:
        if len(df_daily) >= 20:
            recent_high = float(df_daily["high"].iloc[-20:].max())
            recent_low = float(df_daily["low"].iloc[-20:].min())
            last_close = float(df_daily["close"].iloc[-1])
            # Score if price is near a clear support (for BUY) or resistance (for SELL)
            near_support = abs(last_close - recent_low) / recent_low < 0.03
            near_resistance = abs(last_close - recent_high) / recent_high < 0.03
            if direction == "BUY" and near_support:
                sr_score = 1
                notes.append(f"Price near 20-day support ({recent_low:.2f}) — clear stop level.")
            elif direction == "SELL" and near_resistance:
                sr_score = 1
                notes.append(f"Price near 20-day resistance ({recent_high:.2f}) — clear stop level.")
    except Exception:
        pass
    breakdown["key_sr_level"] = sr_score

    # ── Volume confirmation ───────────────────────────────────────────────────
    vol_score = 0
    try:
        if "volume" in df_daily.columns and len(df_daily) >= 20:
            avg_vol = float(df_daily["volume"].iloc[-20:].mean())
            last_vol = float(df_daily["volume"].iloc[-1])
            if last_vol > avg_vol * 1.2:
                vol_score = 1
                notes.append(f"Volume {last_vol:,.0f} above 20-day avg {avg_vol:,.0f} — confirms the move.")
    except Exception:
        pass
    breakdown["volume_confirmation"] = vol_score

    # ── Final score and recommendation ────────────────────────────────────────
    total_score = sum(breakdown.values())

    if total_score >= 5:
        size_rec = "FULL"
    elif total_score >= 3:
        size_rec = "HALF" if total_score == 3 else "FULL"
    else:
        size_rec = "SKIP"

    return MTFResult(
        symbol=symbol,
        direction=direction,
        mtf_score=total_score,
        position_size_recommendation=size_rec,
        weekly_bias=weekly_bias,
        daily_setup=daily_setup,
        score_breakdown=breakdown,
        notes=notes,
    )
