from __future__ import annotations

import pandas as pd

from api.schemas import SignalResult
from engine.technical.indicators import ema as calc_ema
from engine.technical.indicators import rsi as calc_rsi
from engine.strategies.base_strategy import BaseStrategy


class RSIRegimeStrategy(BaseStrategy):
    """
    RSI Regime Strategy

    Uses RSI to identify the market regime:
    - Trend regime (RSI 40–80): pullbacks to 40–50 are BUY opportunities
    - Mean-reversion regime (RSI 20–80 with oscillation): extremes are actionable

    Signal logic:
    - BUY  → RSI < 30 (oversold) in mean-reversion OR RSI pullback to 40–50 in uptrend
    - SELL → RSI > 70 (overbought) in mean-reversion OR RSI pullback to 50–60 in downtrend
    - HOLD → RSI in neutral 45–55 zone
    """

    name = "RSI Regime"
    timeframe = "swing"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=30):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        try:
            rsi = calc_rsi(data["close"], length=14)
            ema_50 = calc_ema(data["close"], length=50)
        except Exception:
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        rsi_now = rsi.iloc[-1]
        ema_now = ema_50.iloc[-1]
        last_close = data["close"].iloc[-1]

        if pd.isna(rsi_now) or pd.isna(ema_now):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        in_uptrend = last_close > ema_now
        in_downtrend = last_close < ema_now

        # Classic oversold / overbought
        if rsi_now < 30:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=round((30 - rsi_now) / 30, 2), timeframe=self.timeframe,
                rationale=f"RSI {rsi_now:.1f} is oversold (< 30). Mean-reversion buy opportunity.",
                metadata={"rsi": round(rsi_now, 2), "ema_50": round(ema_now, 2)},
            )

        if rsi_now > 70:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=round((rsi_now - 70) / 30, 2), timeframe=self.timeframe,
                rationale=f"RSI {rsi_now:.1f} is overbought (> 70). Potential reversal or profit-booking.",
                metadata={"rsi": round(rsi_now, 2), "ema_50": round(ema_now, 2)},
            )

        # Trend regime pullback
        if in_uptrend and 40 <= rsi_now <= 50:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.6, timeframe=self.timeframe,
                rationale=f"RSI {rsi_now:.1f} pulled back to 40–50 zone in uptrend. Trend continuation buy.",
                metadata={"rsi": round(rsi_now, 2), "ema_50": round(ema_now, 2)},
            )

        if in_downtrend and 50 <= rsi_now <= 60:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=0.6, timeframe=self.timeframe,
                rationale=f"RSI {rsi_now:.1f} rallied to 50–60 zone in downtrend. Trend continuation sell.",
                metadata={"rsi": round(rsi_now, 2), "ema_50": round(ema_now, 2)},
            )

        return SignalResult(
            symbol=symbol, strategy=self.name, signal="HOLD",
            strength=0.2, timeframe=self.timeframe,
            rationale=f"RSI {rsi_now:.1f} in neutral zone. No actionable signal.",
            metadata={"rsi": round(rsi_now, 2)},
        )
