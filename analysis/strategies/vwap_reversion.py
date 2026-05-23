from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.indicators import vwap as calc_vwap
from analysis.strategies.base_strategy import BaseStrategy


class VWAPReversionStrategy(BaseStrategy):
    """
    VWAP Mean Reversion

    When price deviates significantly from VWAP (> 1 std dev band),
    a reversion back toward VWAP is expected.

    Signal logic:
    - BUY  → price is > 1 std below VWAP (oversold deviation)
    - SELL → price is > 1 std above VWAP (overbought deviation)
    - HOLD → price is within 1 std band of VWAP
    """

    name = "VWAP Mean Reversion"
    timeframe = "intraday"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=20):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        try:
            vwap_series = calc_vwap(data["high"], data["low"], data["close"], data["volume"])
            if vwap_series is None or vwap_series.empty:
                return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe,
                                            rationale="VWAP computation returned empty result.")
            vwap = vwap_series.iloc[-1]
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe,
                                        rationale="VWAP computation failed.")

        last_close = data["close"].iloc[-1]
        std = data["close"].std()
        upper_band = vwap + std
        lower_band = vwap - std

        if last_close < lower_band:
            strength = min((lower_band - last_close) / std, 1.0)
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=round(strength, 2), timeframe=self.timeframe,
                rationale=f"Price {last_close:.2f} is {((lower_band - last_close) / std):.1f} std below VWAP {vwap:.2f}. Reversion expected.",
                metadata={"vwap": round(vwap, 2), "upper_band": round(upper_band, 2), "lower_band": round(lower_band, 2)},
            )

        if last_close > upper_band:
            strength = min((last_close - upper_band) / std, 1.0)
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=round(strength, 2), timeframe=self.timeframe,
                rationale=f"Price {last_close:.2f} is {((last_close - upper_band) / std):.1f} std above VWAP {vwap:.2f}. Reversion expected.",
                metadata={"vwap": round(vwap, 2), "upper_band": round(upper_band, 2), "lower_band": round(lower_band, 2)},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.3, timeframe=self.timeframe,
            rationale=f"Price {last_close:.2f} is within VWAP bands [{lower_band:.2f} – {upper_band:.2f}].",
            metadata={"vwap": round(vwap, 2)},
        )
