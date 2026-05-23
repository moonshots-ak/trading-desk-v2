from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


class DonchianChannelStrategy(BaseStrategy):
    """
    Donchian Channel Breakout (20/55 Day)

    Donchian channels mark the highest high and lowest low over N periods.
    A close above the upper channel is a bullish breakout; below the lower is bearish.
    Based on the classic Turtle Trading system adapted for Indian equities.

    Signal logic:
    - BUY  → close breaks above 20-period upper channel (with 55-period trend confirmation)
    - SELL → close breaks below 20-period lower channel (with 55-period trend confirmation)
    - HOLD → price within channel
    """

    name = "Donchian Channel Breakout"
    timeframe = "positional"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        short_period: int = kwargs.get("short_period", 20)
        long_period: int = kwargs.get("long_period", 55)

        if not self._has_minimum_bars(data, minimum=long_period + 5):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        upper_short = data["high"].rolling(short_period).max().iloc[-1]
        lower_short = data["low"].rolling(short_period).min().iloc[-1]
        upper_long = data["high"].rolling(long_period).max().iloc[-1]
        lower_long = data["low"].rolling(long_period).min().iloc[-1]

        last_close = data["close"].iloc[-1]
        prev_close = data["close"].iloc[-2]

        # Breakout: current close > upper channel, previous close was inside
        bullish_breakout = last_close >= upper_short and prev_close < upper_short
        bearish_breakout = last_close <= lower_short and prev_close > lower_short

        # Long-period trend filter
        long_bullish = last_close > (upper_long + lower_long) / 2
        long_bearish = last_close < (upper_long + lower_long) / 2

        if bullish_breakout and long_bullish:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.8, timeframe=self.timeframe,
                rationale=f"Close {last_close:.2f} broke above {short_period}-bar Donchian high {upper_short:.2f}. Long-term trend bullish.",
                metadata={"upper_20": round(upper_short, 2), "lower_20": round(lower_short, 2), "upper_55": round(upper_long, 2)},
            )

        if bearish_breakout and long_bearish:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=0.8, timeframe=self.timeframe,
                rationale=f"Close {last_close:.2f} broke below {short_period}-bar Donchian low {lower_short:.2f}. Long-term trend bearish.",
                metadata={"upper_20": round(upper_short, 2), "lower_20": round(lower_short, 2), "lower_55": round(lower_long, 2)},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.2, timeframe=self.timeframe,
            rationale=f"Price {last_close:.2f} inside Donchian channel [{lower_short:.2f} – {upper_short:.2f}].",
            metadata={"upper_20": round(upper_short, 2), "lower_20": round(lower_short, 2)},
        )
