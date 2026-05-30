from __future__ import annotations

import pandas as pd

from api.schemas import SignalResult
from engine.technical.indicators import adx as calc_adx
from engine.technical.indicators import supertrend as calc_supertrend
from engine.strategies.base_strategy import BaseStrategy


class SupertrendADXStrategy(BaseStrategy):
    """
    Supertrend + ADX Trend Confirmation

    Combines Supertrend (directional trend indicator) with ADX
    (Average Directional Index) to filter for strong trends only.

    Signal logic:
    - BUY  → Supertrend is bullish (price above supertrend line) AND ADX > 25
    - SELL → Supertrend is bearish (price below supertrend line) AND ADX > 25
    - HOLD → ADX < 25 (weak trend — avoid trading)
    """

    name = "Supertrend + ADX"
    timeframe = "swing"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=30):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        try:
            st = calc_supertrend(data["high"], data["low"], data["close"], length=10, multiplier=3.0)
            adx_df = calc_adx(data["high"], data["low"], data["close"], length=14)
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe,
                                        rationale="Indicator computation failed.")

        direction = st["direction"].iloc[-1]
        adx_value = adx_df["adx"].iloc[-1]

        if pd.isna(direction) or pd.isna(adx_value):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        is_strong_trend = adx_value > 25

        if direction == 1 and is_strong_trend:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=min(adx_value / 50, 1.0), timeframe=self.timeframe,
                rationale=f"Supertrend bullish. ADX {adx_value:.1f} confirms strong uptrend.",
                metadata={"adx": round(adx_value, 2), "supertrend_direction": int(direction)},
            )

        if direction == -1 and is_strong_trend:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=min(adx_value / 50, 1.0), timeframe=self.timeframe,
                rationale=f"Supertrend bearish. ADX {adx_value:.1f} confirms strong downtrend.",
                metadata={"adx": round(adx_value, 2), "supertrend_direction": int(direction)},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.2, timeframe=self.timeframe,
            rationale=f"ADX {adx_value:.1f} below 25 — weak trend, no trade signal.",
            metadata={"adx": round(adx_value, 2)},
        )
