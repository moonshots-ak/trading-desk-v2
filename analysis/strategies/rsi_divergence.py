from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.indicators import rsi as calc_rsi
from analysis.strategies.base_strategy import BaseStrategy


class RSIDivergenceStrategy(BaseStrategy):
    """
    RSI Divergence Strategy — identifies regular and hidden divergences.

    Regular Divergence (reversal signal):
    - Bullish: price makes a lower low, RSI makes a higher low  → BUY
    - Bearish: price makes a higher high, RSI makes a lower high → SELL

    Hidden Divergence (continuation signal):
    - Bullish: price makes a higher low, RSI makes a lower low  → BUY  (uptrend continuation)
    - Bearish: price makes a lower high, RSI makes a higher high → SELL (downtrend continuation)

    Strength grading:
    - 2 swing point comparison = standard
    - RSI in extreme zone (< 35 for bullish, > 65 for bearish) = stronger
    - Volume declining during divergence = strongest

    Only the most recent divergence within the lookback window is reported.
    """

    name = "RSI Divergence"
    timeframe = "swing"

    # Number of bars to look back when scanning for divergences
    LOOKBACK = 90
    # Minimum bars between swing points
    SWING_WINDOW = 5

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=self.LOOKBACK):
            return SignalResult.neutral(
                symbol=symbol,
                strategy=self.name,
                timeframe=self.timeframe,
                rationale="Insufficient bars for divergence scan (need 90).",
            )

        try:
            window = data.iloc[-self.LOOKBACK :].copy()
            rsi_series = calc_rsi(window["close"], length=14)
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        if rsi_series.isna().all():
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        close = window["close"]
        volume = window.get("volume", pd.Series(dtype=float))

        # Identify swing lows (for bullish signals) and swing highs (for bearish)
        sw = self.SWING_WINDOW
        low_idx = self._swing_indices(window["low"], sw, direction="low")
        high_idx = self._swing_indices(window["high"], sw, direction="high")

        # ── Bullish Regular Divergence ─────────────────────────────────────────
        if len(low_idx) >= 2:
            i1, i2 = low_idx[-2], low_idx[-1]
            price_ll = close.iloc[i2] < close.iloc[i1]  # price lower low
            rsi_hl = rsi_series.iloc[i2] > rsi_series.iloc[i1]  # RSI higher low
            if price_ll and rsi_hl:
                rsi_val = rsi_series.iloc[-1]
                strength = self._strength(
                    rsi_val=rsi_val,
                    extreme_low=35,
                    extreme_high=None,
                    bullish=True,
                    close=close,
                    volume=volume,
                    i1=i1,
                    i2=i2,
                )
                return SignalResult(
                    symbol=symbol,
                    strategy=self.name,
                    signal="BUY",
                    strength=round(strength, 2),
                    timeframe=self.timeframe,
                    rationale=(
                        f"Bullish regular divergence: price lower low ({close.iloc[i1]:.2f}→{close.iloc[i2]:.2f}) "
                        f"but RSI higher low ({rsi_series.iloc[i1]:.1f}→{rsi_series.iloc[i2]:.1f}). "
                        f"Reversal signal."
                    ),
                    metadata={
                        "divergence_type": "regular_bullish",
                        "rsi_at_signal": round(rsi_val, 2),
                        "price_swing1": round(float(close.iloc[i1]), 2),
                        "price_swing2": round(float(close.iloc[i2]), 2),
                        "rsi_swing1": round(float(rsi_series.iloc[i1]), 2),
                        "rsi_swing2": round(float(rsi_series.iloc[i2]), 2),
                    },
                )

        # ── Bearish Regular Divergence ─────────────────────────────────────────
        if len(high_idx) >= 2:
            i1, i2 = high_idx[-2], high_idx[-1]
            price_hh = close.iloc[i2] > close.iloc[i1]  # price higher high
            rsi_lh = rsi_series.iloc[i2] < rsi_series.iloc[i1]  # RSI lower high
            if price_hh and rsi_lh:
                rsi_val = rsi_series.iloc[-1]
                strength = self._strength(
                    rsi_val=rsi_val,
                    extreme_low=None,
                    extreme_high=65,
                    bullish=False,
                    close=close,
                    volume=volume,
                    i1=i1,
                    i2=i2,
                )
                return SignalResult(
                    symbol=symbol,
                    strategy=self.name,
                    signal="SELL",
                    strength=round(strength, 2),
                    timeframe=self.timeframe,
                    rationale=(
                        f"Bearish regular divergence: price higher high ({close.iloc[i1]:.2f}→{close.iloc[i2]:.2f}) "
                        f"but RSI lower high ({rsi_series.iloc[i1]:.1f}→{rsi_series.iloc[i2]:.1f}). "
                        f"Reversal signal."
                    ),
                    metadata={
                        "divergence_type": "regular_bearish",
                        "rsi_at_signal": round(rsi_val, 2),
                        "price_swing1": round(float(close.iloc[i1]), 2),
                        "price_swing2": round(float(close.iloc[i2]), 2),
                        "rsi_swing1": round(float(rsi_series.iloc[i1]), 2),
                        "rsi_swing2": round(float(rsi_series.iloc[i2]), 2),
                    },
                )

        # ── Bullish Hidden Divergence (continuation) ───────────────────────────
        if len(low_idx) >= 2:
            i1, i2 = low_idx[-2], low_idx[-1]
            price_hl = close.iloc[i2] > close.iloc[i1]   # price higher low
            rsi_ll = rsi_series.iloc[i2] < rsi_series.iloc[i1]  # RSI lower low
            if price_hl and rsi_ll:
                rsi_val = rsi_series.iloc[-1]
                strength = self._strength(
                    rsi_val=rsi_val,
                    extreme_low=40,
                    extreme_high=None,
                    bullish=True,
                    close=close,
                    volume=volume,
                    i1=i1,
                    i2=i2,
                ) * 0.85  # hidden div slightly weaker
                return SignalResult(
                    symbol=symbol,
                    strategy=self.name,
                    signal="BUY",
                    strength=round(strength, 2),
                    timeframe=self.timeframe,
                    rationale=(
                        f"Bullish hidden divergence: price higher low ({close.iloc[i1]:.2f}→{close.iloc[i2]:.2f}) "
                        f"but RSI lower low ({rsi_series.iloc[i1]:.1f}→{rsi_series.iloc[i2]:.1f}). "
                        f"Uptrend continuation signal."
                    ),
                    metadata={
                        "divergence_type": "hidden_bullish",
                        "rsi_at_signal": round(rsi_val, 2),
                    },
                )

        # ── Bearish Hidden Divergence (continuation) ───────────────────────────
        if len(high_idx) >= 2:
            i1, i2 = high_idx[-2], high_idx[-1]
            price_lh = close.iloc[i2] < close.iloc[i1]   # price lower high
            rsi_hh = rsi_series.iloc[i2] > rsi_series.iloc[i1]  # RSI higher high
            if price_lh and rsi_hh:
                rsi_val = rsi_series.iloc[-1]
                strength = self._strength(
                    rsi_val=rsi_val,
                    extreme_low=None,
                    extreme_high=60,
                    bullish=False,
                    close=close,
                    volume=volume,
                    i1=i1,
                    i2=i2,
                ) * 0.85
                return SignalResult(
                    symbol=symbol,
                    strategy=self.name,
                    signal="SELL",
                    strength=round(strength, 2),
                    timeframe=self.timeframe,
                    rationale=(
                        f"Bearish hidden divergence: price lower high ({close.iloc[i1]:.2f}→{close.iloc[i2]:.2f}) "
                        f"but RSI higher high ({rsi_series.iloc[i1]:.1f}→{rsi_series.iloc[i2]:.1f}). "
                        f"Downtrend continuation signal."
                    ),
                    metadata={
                        "divergence_type": "hidden_bearish",
                        "rsi_at_signal": round(rsi_val, 2),
                    },
                )

        return SignalResult.neutral(
            symbol=symbol,
            strategy=self.name,
            timeframe=self.timeframe,
            rationale="No divergence pattern detected in the last 90 bars.",
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _swing_indices(
        self,
        series: pd.Series,
        window: int,
        direction: str,
    ) -> list[int]:
        """
        Return integer positions of swing highs or lows within the series.

        A swing low at position i means series[i] is the minimum within
        [i-window, i+window]. Similarly for swing high.
        """
        values = series.values
        n = len(values)
        indices: list[int] = []
        for i in range(window, n - window):
            segment = values[i - window : i + window + 1]
            if direction == "low" and values[i] == np.min(segment):
                indices.append(i)
            elif direction == "high" and values[i] == np.max(segment):
                indices.append(i)
        return indices

    def _strength(
        self,
        rsi_val: float,
        extreme_low: float | None,
        extreme_high: float | None,
        bullish: bool,
        close: pd.Series,
        volume: pd.Series,
        i1: int,
        i2: int,
    ) -> float:
        """Grade divergence strength 0.4 – 1.0."""
        base = 0.5

        # RSI in extreme zone boosts strength
        if bullish and extreme_low and rsi_val < extreme_low:
            base += 0.2
        if not bullish and extreme_high and rsi_val > extreme_high:
            base += 0.2

        # Volume declining during divergence boosts strength
        if not volume.empty and len(volume) > i2:
            try:
                v1 = float(volume.iloc[i1])
                v2 = float(volume.iloc[i2])
                if v1 > 0 and v2 < v1 * 0.8:
                    base += 0.15
            except Exception:
                pass

        # Price divergence magnitude boosts signal slightly
        try:
            pct_diff = abs(float(close.iloc[i2]) - float(close.iloc[i1])) / float(close.iloc[i1])
            base += min(pct_diff * 2, 0.15)
        except Exception:
            pass

        return min(base, 1.0)
