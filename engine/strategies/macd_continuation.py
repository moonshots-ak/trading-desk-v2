from __future__ import annotations

import pandas as pd

from api.schemas import SignalResult
from engine.technical.indicators import ema as calc_ema
from engine.technical.indicators import macd as calc_macd
from engine.strategies.base_strategy import BaseStrategy


class MACDContinuationStrategy(BaseStrategy):
    """
    MACD Trend Continuation with Higher-Timeframe Filter

    Uses MACD (12, 26, 9) for signal generation. A higher-timeframe EMA (200)
    is used as a trend filter to avoid counter-trend trades.

    Signal logic:
    - BUY  → MACD line crosses above signal line AND price > EMA200 (uptrend)
    - SELL → MACD line crosses below signal line AND price < EMA200 (downtrend)
    - HOLD → Cross against the higher-timeframe trend or no cross
    """

    name = "MACD Trend Continuation"
    timeframe = "positional"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=210):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        try:
            macd_df = calc_macd(data["close"], fast=12, slow=26, signal=9)
            ema_200 = calc_ema(data["close"], length=200)
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        macd_now = macd_df["macd"].iloc[-1]
        macd_prev = macd_df["macd"].iloc[-2]
        sig_now = macd_df["signal"].iloc[-1]
        sig_prev = macd_df["signal"].iloc[-2]
        ema200_now = ema_200.iloc[-1]
        last_close = data["close"].iloc[-1]

        bullish_cross = macd_prev < sig_prev and macd_now > sig_now
        bearish_cross = macd_prev > sig_prev and macd_now < sig_now
        above_ema200 = last_close > ema200_now

        if bullish_cross and above_ema200:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.75, timeframe=self.timeframe,
                rationale=f"MACD bullish crossover above signal line. Price {last_close:.2f} above EMA200 {ema200_now:.2f}.",
                metadata={"macd": round(macd_now, 4), "signal": round(sig_now, 4), "ema_200": round(ema200_now, 2)},
            )

        if bearish_cross and not above_ema200:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=0.75, timeframe=self.timeframe,
                rationale=f"MACD bearish crossover below signal line. Price {last_close:.2f} below EMA200 {ema200_now:.2f}.",
                metadata={"macd": round(macd_now, 4), "signal": round(sig_now, 4), "ema_200": round(ema200_now, 2)},
            )

        trend_desc = "above" if above_ema200 else "below"
        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.2, timeframe=self.timeframe,
            rationale=f"No MACD crossover or cross is counter-trend. Price {trend_desc} EMA200.",
            metadata={"macd": round(macd_now, 4), "ema_200": round(ema200_now, 2)},
        )
