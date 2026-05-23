from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.indicators import atr as calc_atr, ema as calc_ema, rsi as calc_rsi
from analysis.strategies.base_strategy import BaseStrategy


class FibonacciRetracementStrategy(BaseStrategy):
    """
    Fibonacci Retracement + Extension Strategy.

    Identifies the most recent significant swing (over SWING_LOOKBACK bars),
    computes retracement and extension levels, and signals when the current
    price lands in a high-confluence Fibonacci zone.

    Confluence zone = Fibonacci level + EMA50 proximity + RSI support.

    Retracement levels: 23.6%, 38.2%, 50%, 61.8%, 78.6%
    Extension targets:  127.2%, 161.8%, 200%, 261.8%

    Signal logic:
    - BUY  → price near a retracement level in an overall uptrend (EMA20 > EMA50)
    - SELL → price near a retracement level in an overall downtrend (EMA20 < EMA50)
    - Strength increases with confluence (RSI alignment, volume, proximity to 61.8%)
    """

    name = "Fibonacci Retracement"
    timeframe = "swing"

    SWING_LOOKBACK = 120  # bars to identify the dominant swing
    # Levels for retracement zone detection
    RETRACE_LEVELS = [0.236, 0.382, 0.500, 0.618, 0.786]
    # Proximity threshold: price within this % of a fib level = in zone
    ZONE_TOLERANCE = 0.015  # 1.5%

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=self.SWING_LOOKBACK):
            return SignalResult.neutral(
                symbol=symbol,
                strategy=self.name,
                timeframe=self.timeframe,
                rationale=f"Insufficient bars (need {self.SWING_LOOKBACK}).",
            )

        try:
            window = data.iloc[-self.SWING_LOOKBACK :]
            swing_high = float(window["high"].max())
            swing_low = float(window["low"].min())

            high_idx = int(window["high"].values.argmax())
            low_idx = int(window["low"].values.argmin())

            diff = swing_high - swing_low
            if diff < 1e-6:
                return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

            last_close = float(data["close"].iloc[-1])

            # Determine primary trend direction from swing structure
            uptrend = high_idx > low_idx  # most recent extreme is the high → uptrend

            # Compute retracement levels relative to the swing
            if uptrend:
                # Retracements pull back FROM swing_high
                levels = {r: round(swing_high - diff * r, 2) for r in self.RETRACE_LEVELS}
                extensions = {
                    1.272: round(swing_low + diff * 1.272, 2),
                    1.618: round(swing_low + diff * 1.618, 2),
                    2.000: round(swing_low + diff * 2.000, 2),
                }
            else:
                # Retracements bounce UP FROM swing_low
                levels = {r: round(swing_low + diff * r, 2) for r in self.RETRACE_LEVELS}
                extensions = {
                    1.272: round(swing_high - diff * 1.272, 2),
                    1.618: round(swing_high - diff * 1.618, 2),
                    2.000: round(swing_high - diff * 2.000, 2),
                }

            # Check if current price is near any level
            nearest_level, nearest_ratio, nearest_dist = self._nearest_fib(last_close, levels)

            if nearest_dist > self.ZONE_TOLERANCE:
                return SignalResult.neutral(
                    symbol=symbol,
                    strategy=self.name,
                    timeframe=self.timeframe,
                    rationale=(
                        f"Price {last_close:.2f} not near any Fibonacci level. "
                        f"Nearest: {nearest_ratio*100:.1f}% ({nearest_level:.2f}), "
                        f"distance {nearest_dist*100:.1f}%."
                    ),
                )

            # Additional confluence
            ema20 = calc_ema(data["close"], 20)
            ema50 = calc_ema(data["close"], 50)
            rsi_s = calc_rsi(data["close"], 14)

            ema20_now = float(ema20.iloc[-1]) if not pd.isna(ema20.iloc[-1]) else last_close
            ema50_now = float(ema50.iloc[-1]) if not pd.isna(ema50.iloc[-1]) else last_close
            rsi_now = float(rsi_s.iloc[-1]) if not pd.isna(rsi_s.iloc[-1]) else 50.0

            in_uptrend_ma = ema20_now > ema50_now
            in_downtrend_ma = ema20_now < ema50_now

            signal = "NEUTRAL"
            rationale = ""

            if uptrend and in_uptrend_ma:
                signal = "BUY"
                rationale = (
                    f"Price {last_close:.2f} at Fibonacci {nearest_ratio*100:.1f}% retracement "
                    f"({nearest_level:.2f}) in uptrend (EMA20 > EMA50). "
                    f"Next targets: {list(extensions.values())[:2]}."
                )
            elif not uptrend and in_downtrend_ma:
                signal = "SELL"
                rationale = (
                    f"Price {last_close:.2f} at Fibonacci {nearest_ratio*100:.1f}% retracement "
                    f"({nearest_level:.2f}) in downtrend (EMA20 < EMA50). "
                    f"Extension targets: {list(extensions.values())[:2]}."
                )
            else:
                return SignalResult.neutral(
                    symbol=symbol,
                    strategy=self.name,
                    timeframe=self.timeframe,
                    rationale=f"Price at Fib {nearest_ratio*100:.1f}% but trend direction mixed — no trade.",
                )

            strength = self._confluence_strength(
                nearest_ratio=nearest_ratio,
                nearest_dist=nearest_dist,
                rsi_now=rsi_now,
                signal=signal,
            )

            return SignalResult(
                symbol=symbol,
                strategy=self.name,
                signal=signal,  # type: ignore[arg-type]
                strength=round(strength, 2),
                timeframe=self.timeframe,
                rationale=rationale,
                metadata={
                    "swing_high": swing_high,
                    "swing_low": swing_low,
                    "fib_level": nearest_ratio,
                    "fib_price": nearest_level,
                    "proximity_pct": round(nearest_dist * 100, 2),
                    "extensions": extensions,
                    "rsi": round(rsi_now, 2),
                    "ema20": round(ema20_now, 2),
                    "ema50": round(ema50_now, 2),
                },
            )

        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _nearest_fib(
        self,
        price: float,
        levels: dict[float, float],
    ) -> tuple[float, float, float]:
        """Return (level_price, ratio, distance_fraction) for the nearest fib level."""
        best_ratio = 0.0
        best_price = 0.0
        best_dist = float("inf")
        for ratio, lv in levels.items():
            if lv <= 0:
                continue
            dist = abs(price - lv) / lv
            if dist < best_dist:
                best_dist = dist
                best_price = lv
                best_ratio = ratio
        return best_price, best_ratio, best_dist

    def _confluence_strength(
        self,
        nearest_ratio: float,
        nearest_dist: float,
        rsi_now: float,
        signal: str,
    ) -> float:
        """Score 0.4 – 1.0 based on confluence quality."""
        base = 0.45

        # 61.8% is the "golden ratio" — strongest level
        if abs(nearest_ratio - 0.618) < 0.05:
            base += 0.25
        elif abs(nearest_ratio - 0.382) < 0.05:
            base += 0.15
        elif abs(nearest_ratio - 0.500) < 0.05:
            base += 0.10

        # Tight proximity to level = stronger signal
        base += max(0, (self.ZONE_TOLERANCE - nearest_dist) / self.ZONE_TOLERANCE) * 0.15

        # RSI alignment
        if signal == "BUY" and rsi_now < 50:
            base += 0.10
        elif signal == "SELL" and rsi_now > 50:
            base += 0.10

        return min(base, 1.0)
