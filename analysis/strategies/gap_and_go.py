from __future__ import annotations

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


class GapAndGoStrategy(BaseStrategy):
    """
    Gap-and-Go / Gap-Fill Framework

    A gap occurs when today's open is significantly above or below yesterday's close.
    - Gap-and-Go: trade in the direction of the gap (momentum continuation)
    - Gap-Fill: fade the gap (mean reversion if gap is large)

    Signal logic:
    - BUY  → gap-up > 1% that holds above gap level (gap-and-go momentum)
    - SELL → gap-down > 1% that fails to recover (gap-and-go short)
    - HOLD → small gap or gap has been filled — no clean setup
    """

    name = "Gap and Go"
    timeframe = "intraday"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=3):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        gap_threshold_pct: float = kwargs.get("gap_threshold_pct", 1.0)

        prev_close = data["close"].iloc[-2]
        today_open = data["open"].iloc[-1]
        last_close = data["close"].iloc[-1]

        gap_pct = (today_open - prev_close) / prev_close * 100

        is_gap_up = gap_pct >= gap_threshold_pct
        is_gap_down = gap_pct <= -gap_threshold_pct

        # Gap holds: price above open (for gap-up) or below open (for gap-down)
        gap_held_up = last_close >= today_open
        gap_held_down = last_close <= today_open

        if is_gap_up and gap_held_up:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=min(abs(gap_pct) / 3, 1.0), timeframe=self.timeframe,
                rationale=f"Gap-up {gap_pct:.2f}% from {prev_close:.2f} to open {today_open:.2f}. Gap holding — momentum continuation.",
                metadata={"gap_pct": round(gap_pct, 2), "prev_close": round(prev_close, 2), "today_open": round(today_open, 2)},
            )

        if is_gap_down and gap_held_down:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="SELL",
                strength=min(abs(gap_pct) / 3, 1.0), timeframe=self.timeframe,
                rationale=f"Gap-down {gap_pct:.2f}% from {prev_close:.2f} to open {today_open:.2f}. Gap holding — momentum continuation.",
                metadata={"gap_pct": round(gap_pct, 2), "prev_close": round(prev_close, 2), "today_open": round(today_open, 2)},
            )

        return SignalResult.neutral(
            symbol=symbol, strategy=self.name, timeframe=self.timeframe,
            rationale=f"Gap {gap_pct:.2f}% — below threshold or gap has been filled.",
        )
