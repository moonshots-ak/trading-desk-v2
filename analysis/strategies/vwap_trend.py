from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.indicators import vwap as calc_vwap
from analysis.strategies.base_strategy import BaseStrategy


class VWAPTrendStrategy(BaseStrategy):
    """
    VWAP Trend Follow

    Uses VWAP as a dynamic support/resistance level.
    When price is above VWAP with increasing volume, trend is bullish.

    Signal logic:
    - BUY  → price above VWAP, volume expanding, last 3 closes all above VWAP
    - SELL → price below VWAP, volume expanding, last 3 closes all below VWAP
    - HOLD → mixed signals
    """

    name = "VWAP Trend Follow"
    timeframe = "intraday"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=20):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        try:
            vwap_series = calc_vwap(data["high"], data["low"], data["close"], data["volume"])
            if vwap_series is None or vwap_series.empty:
                return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        last_3_close = data["close"].iloc[-3:]
        last_3_vwap = vwap_series.iloc[-3:]
        last_volume = data["volume"].iloc[-1]
        avg_volume = data["volume"].rolling(20).mean().iloc[-1]
        volume_expanding = last_volume > avg_volume

        all_above = all(c > v for c, v in zip(last_3_close, last_3_vwap))
        all_below = all(c < v for c, v in zip(last_3_close, last_3_vwap))

        vwap_now = vwap_series.iloc[-1]
        close_now = data["close"].iloc[-1]

        if all_above and volume_expanding:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.7, timeframe=self.timeframe,
                rationale=f"Price {close_now:.2f} trending above VWAP {vwap_now:.2f} for 3 bars with volume expansion.",
                metadata={"vwap": round(vwap_now, 2), "volume_ratio": round(last_volume / avg_volume, 2)},
            )

        if all_below and volume_expanding:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=0.7, timeframe=self.timeframe,
                rationale=f"Price {close_now:.2f} trending below VWAP {vwap_now:.2f} for 3 bars with volume expansion.",
                metadata={"vwap": round(vwap_now, 2), "volume_ratio": round(last_volume / avg_volume, 2)},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.3, timeframe=self.timeframe,
            rationale="No clear VWAP trend direction established.",
            metadata={"vwap": round(vwap_now, 2)},
        )
