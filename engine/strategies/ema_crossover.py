from __future__ import annotations

import pandas as pd

from api.schemas import SignalResult
from engine.technical.indicators import atr as calc_atr
from engine.technical.indicators import ema as calc_ema
from engine.strategies.base_strategy import BaseStrategy


class EMACrossoverStrategy(BaseStrategy):
    """
    EMA Crossover with ATR Stop

    Uses a 9/21 EMA crossover (intraday) or 20/50 EMA crossover (swing/positional).
    ATR is used to filter out low-volatility false signals.

    Signal logic:
    - BUY  → fast EMA crosses above slow EMA with ATR > threshold
    - SELL → fast EMA crosses below slow EMA with ATR > threshold
    - HOLD → no recent crossover or ATR too low
    """

    name = "EMA Crossover"
    timeframe = "swing"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=60):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        fast_period: int = kwargs.get("fast_period", 20)
        slow_period: int = kwargs.get("slow_period", 50)

        try:
            ema_fast = calc_ema(data["close"], length=fast_period)
            ema_slow = calc_ema(data["close"], length=slow_period)
            atr = calc_atr(data["high"], data["low"], data["close"], length=14)
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        if ema_fast is None or ema_slow is None or atr is None:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        last_fast = ema_fast.iloc[-1]
        prev_fast = ema_fast.iloc[-2]
        last_slow = ema_slow.iloc[-1]
        prev_slow = ema_slow.iloc[-2]
        atr_value = atr.iloc[-1]
        avg_price = data["close"].iloc[-1]
        atr_pct = (atr_value / avg_price) * 100

        bullish_cross = prev_fast < prev_slow and last_fast > last_slow
        bearish_cross = prev_fast > prev_slow and last_fast < last_slow
        sufficient_volatility = atr_pct > 0.3

        if bullish_cross and sufficient_volatility:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.7, timeframe=self.timeframe,
                rationale=f"EMA{fast_period} ({last_fast:.2f}) crossed above EMA{slow_period} ({last_slow:.2f}). ATR {atr_pct:.2f}%.",
                metadata={"ema_fast": round(last_fast, 2), "ema_slow": round(last_slow, 2), "atr_pct": round(atr_pct, 2)},
            )

        if bearish_cross and sufficient_volatility:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=0.7, timeframe=self.timeframe,
                rationale=f"EMA{fast_period} ({last_fast:.2f}) crossed below EMA{slow_period} ({last_slow:.2f}). ATR {atr_pct:.2f}%.",
                metadata={"ema_fast": round(last_fast, 2), "ema_slow": round(last_slow, 2), "atr_pct": round(atr_pct, 2)},
            )

        trend = "above" if last_fast > last_slow else "below"
        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.3, timeframe=self.timeframe,
            rationale=f"No recent EMA crossover. EMA{fast_period} is {trend} EMA{slow_period}.",
            metadata={"ema_fast": round(last_fast, 2), "ema_slow": round(last_slow, 2)},
        )
