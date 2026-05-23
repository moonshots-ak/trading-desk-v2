from __future__ import annotations

from datetime import date

import pandas as pd

from analysis.api.schemas import SignalResult
from analysis.strategies.base_strategy import BaseStrategy


def _last_thursday_of_month(year: int, month: int) -> date:
    """Return the date of the last Thursday in the given month."""
    import calendar
    last_day = calendar.monthrange(year, month)[1]
    d = date(year, month, last_day)
    # Thursday is weekday 3
    offset = (d.weekday() - 3) % 7
    return date(year, month, last_day - offset)


class ExpiryCalendarStrategy(BaseStrategy):
    """
    Expiry Week / Calendar Effect Strategy

    Indian F&O markets exhibit distinct behavioural patterns around:
    - Weekly expiry (every Thursday)
    - Monthly expiry (last Thursday of the month)
    - Expiry week: typically higher volatility, pin risk around strikes

    Signal logic:
    - Expiry day or day before: raise volatility warning, suggest caution
    - Post-expiry Monday/Tuesday: historically bullish bias in NIFTY
    - No expiry context: NEUTRAL
    """

    name = "Expiry Calendar Effect"
    timeframe = "intraday"

    def evaluate(self, symbol: str, data: pd.DataFrame, **kwargs) -> SignalResult:
        if not self._has_minimum_bars(data, minimum=2):
            return SignalResult.neutral(symbol=symbol, strategy=self.name, timeframe=self.timeframe)

        last_date = data.index[-1]
        if hasattr(last_date, "date"):
            eval_date = last_date.date()
        else:
            eval_date = last_date

        year, month = eval_date.year, eval_date.month
        monthly_expiry = _last_thursday_of_month(year, month)
        days_to_monthly = (monthly_expiry - eval_date).days
        weekday = eval_date.weekday()  # 3 = Thursday

        # On or day before monthly expiry
        if days_to_monthly in (0, 1):
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="HOLD",
                strength=0.6, timeframe=self.timeframe,
                rationale=f"Monthly F&O expiry on {monthly_expiry}. Elevated volatility and pin risk. Exercise caution.",
                metadata={"monthly_expiry": str(monthly_expiry), "days_to_expiry": days_to_monthly},
            )

        # Post-expiry (Friday after monthly expiry or Monday-Tuesday after weekly expiry)
        if days_to_monthly in (-1, -2) and weekday in (0, 1):
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="BUY",
                strength=0.45, timeframe=self.timeframe,
                rationale="Post-expiry Monday/Tuesday — historically mild bullish bias in NIFTY50 as new positions are built.",
                metadata={"monthly_expiry": str(monthly_expiry), "eval_date": str(eval_date)},
            )

        # Weekly Thursday (expiry day)
        if weekday == 3:
            return SignalResult(
                symbol=symbol, strategy=self.name, signal="HOLD",
                strength=0.5, timeframe=self.timeframe,
                rationale="Weekly expiry Thursday. Option sellers face max pain pressure. Avoid directional bets near key strikes.",
                metadata={"eval_date": str(eval_date)},
            )

        return SignalResult.neutral(
            symbol=symbol, strategy=self.name, timeframe=self.timeframe,
            rationale="No expiry-related calendar effect applicable today.",
        )
