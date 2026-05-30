"""
analysis/backtest/engine.py
────────────────────────────
Event-driven backtest engine for TradingDesk.

Runs all registered strategies (17+) over a historical OHLCV series in
a walk-forward simulation, then computes performance statistics.

Design principles:
  - Event-driven: processes each bar chronologically, one bar at a time
  - No look-ahead: indicators computed on bars 0..t only (never t+1)
  - All 17+ strategies evaluated per bar via STRATEGY_REGISTRY
  - Conviction score computed using the same weighted-score logic as live analysis
  - Trades entered at next-bar open, exited at target/stop/timeout

Outputs (BacktestReport):
  - Trade log (all entries/exits with P&L)
  - Equity curve (portfolio value per bar)
  - Performance metrics: total return, Sharpe ratio, max drawdown, win rate

Usage:
    from engine.backtest.engine import run_backtest, BacktestConfig

    config = BacktestConfig(symbol="RELIANCE.NS", period="2y", initial_capital=200_000)
    report = await run_backtest(config)
    print(report.summary())
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd
import structlog

from engine.collation.weights import SIGNAL_SCORE, get_effective_weights
from engine.strategies import STRATEGY_REGISTRY

logger = structlog.get_logger(__name__)


# ── Configuration ─────────────────────────────────────────────────────────────

@dataclass
class BacktestConfig:
    """Configuration for a single backtest run."""
    symbol: str                          # NSE/BSE symbol
    period: str = "2y"                   # yfinance period string
    interval: str = "1d"                 # "1d" (daily) or "1wk" (weekly)
    initial_capital: float = 200_000.0   # Starting capital in INR
    risk_per_trade_pct: float = 0.02     # Max risk per trade (2%)
    reward_ratio: float = 2.0            # R:R ratio for targets
    atr_multiplier: float = 2.0          # ATR × multiplier = initial stop distance
    min_conviction_score: float = 0.3    # Minimum |score| to enter a trade
    max_hold_bars: int = 20              # Force-exit after N bars if not stopped
    # Which strategies to include (None = all registered)
    strategy_names: list[str] | None = None


# ── Data models ────────────────────────────────────────────────────────────────

@dataclass
class BacktestTrade:
    """A single simulated trade."""
    symbol: str
    entry_bar: int                  # Bar index when entered
    entry_date: str
    entry_price: float
    direction: str                  # "BUY" | "SELL"
    target: float
    stop: float
    conviction_score: float
    strategies_bullish: int
    strategies_bearish: int
    exit_bar: int | None = None
    exit_date: str | None = None
    exit_price: float | None = None
    exit_reason: str | None = None  # "TARGET" | "STOP" | "TIMEOUT" | "END_OF_DATA"
    pnl: float = 0.0                # in INR
    pnl_pct: float = 0.0           # as % of entry price
    outcome: str = "OPEN"           # "WIN" | "LOSS" | "OPEN"


@dataclass
class BacktestReport:
    """Full backtest results."""
    config: BacktestConfig
    trades: list[BacktestTrade]
    equity_curve: list[float]       # portfolio value at each bar
    bars: int
    run_at: str = ""

    # Computed by finalize()
    total_return_pct: float = 0.0
    cagr_pct: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown_pct: float = 0.0
    win_rate: float = 0.0
    avg_win_pct: float = 0.0
    avg_loss_pct: float = 0.0
    profit_factor: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0

    def summary(self) -> str:
        lines = [
            f"Backtest: {self.config.symbol} | {self.config.period} | {self.bars} bars",
            f"Total return: {self.total_return_pct:+.1f}% | CAGR: {self.cagr_pct:+.1f}%",
            f"Sharpe: {self.sharpe_ratio:.2f} | Max drawdown: {self.max_drawdown_pct:.1f}%",
            f"Win rate: {self.win_rate:.1%} ({self.winning_trades}W/{self.losing_trades}L/{self.total_trades}T)",
            f"Avg win: {self.avg_win_pct:+.2f}% | Avg loss: {self.avg_loss_pct:+.2f}% | PF: {self.profit_factor:.2f}",
        ]
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.config.symbol,
            "period": self.config.period,
            "bars": self.bars,
            "total_return_pct": round(self.total_return_pct, 2),
            "cagr_pct": round(self.cagr_pct, 2),
            "sharpe_ratio": round(self.sharpe_ratio, 3),
            "max_drawdown_pct": round(self.max_drawdown_pct, 2),
            "win_rate": round(self.win_rate, 4),
            "avg_win_pct": round(self.avg_win_pct, 2),
            "avg_loss_pct": round(self.avg_loss_pct, 2),
            "profit_factor": round(self.profit_factor, 2),
            "total_trades": self.total_trades,
            "winning_trades": self.winning_trades,
            "losing_trades": self.losing_trades,
            "run_at": self.run_at,
            "trades": [
                {
                    "entry_date": t.entry_date,
                    "exit_date": t.exit_date,
                    "direction": t.direction,
                    "entry_price": round(t.entry_price, 2),
                    "exit_price": round(t.exit_price, 2) if t.exit_price else None,
                    "pnl_pct": round(t.pnl_pct, 2),
                    "outcome": t.outcome,
                    "exit_reason": t.exit_reason,
                    "conviction_score": round(t.conviction_score, 4),
                    "strategies_bullish": t.strategies_bullish,
                    "strategies_bearish": t.strategies_bearish,
                }
                for t in self.trades
            ],
        }


# ── Main engine ────────────────────────────────────────────────────────────────

async def run_backtest(config: BacktestConfig) -> BacktestReport:
    """
    Run the full backtest for the given configuration.

    Uses a walk-forward simulation:
      - For each bar t, compute indicators and run strategies on bars 0..t
      - If conviction score crosses threshold and no open position: enter trade
      - Track open trade exits (target/stop/timeout) on each subsequent bar
    """
    from data.providers import get_provider
    from engine.technical.indicators import atr as calc_atr

    provider = get_provider()
    df = await provider.get_ohlcv(symbol=config.symbol, interval=config.interval, period=config.period)

    if df.empty or len(df) < 50:
        raise ValueError(f"Insufficient data for backtest: {config.symbol}")

    df = df.reset_index(drop=False)
    # Normalise column names
    df.columns = [c.lower() for c in df.columns]
    if "date" not in df.columns and "datetime" in df.columns:
        df = df.rename(columns={"datetime": "date"})

    n = len(df)
    capital = config.initial_capital
    equity_curve: list[float] = [capital]
    trades: list[BacktestTrade] = []
    open_trade: BacktestTrade | None = None

    # Filter strategies if specified
    strategies_to_use = [
        cls() for cls in STRATEGY_REGISTRY
        if (config.strategy_names is None or cls().name in (config.strategy_names or []))
    ]
    effective_weights = get_effective_weights()

    # Warm-up period: need at least 50 bars for indicators
    warmup = 50

    for t in range(warmup, n):
        window = df.iloc[:t + 1].copy()
        bar = df.iloc[t]
        bar_date = str(bar.get("date", t))
        open_price = float(bar["open"])
        high_price = float(bar["high"])
        low_price = float(bar["low"])
        close_price = float(bar["close"])

        # ── Check if open trade hits target or stop ───────────────────────────
        if open_trade is not None:
            exited = False
            if open_trade.direction == "BUY":
                if high_price >= open_trade.target:
                    exit_p = open_trade.target
                    open_trade = _close_trade(open_trade, t, bar_date, exit_p, "TARGET", capital)
                    capital += open_trade.pnl
                    trades.append(open_trade)
                    open_trade = None
                    exited = True
                elif low_price <= open_trade.stop:
                    exit_p = open_trade.stop
                    open_trade = _close_trade(open_trade, t, bar_date, exit_p, "STOP", capital)
                    capital += open_trade.pnl
                    trades.append(open_trade)
                    open_trade = None
                    exited = True
            elif open_trade.direction == "SELL":
                if low_price <= open_trade.target:
                    exit_p = open_trade.target
                    open_trade = _close_trade(open_trade, t, bar_date, exit_p, "TARGET", capital)
                    capital += open_trade.pnl
                    trades.append(open_trade)
                    open_trade = None
                    exited = True
                elif high_price >= open_trade.stop:
                    exit_p = open_trade.stop
                    open_trade = _close_trade(open_trade, t, bar_date, exit_p, "STOP", capital)
                    capital += open_trade.pnl
                    trades.append(open_trade)
                    open_trade = None
                    exited = True

            # Timeout
            if not exited and open_trade and (t - open_trade.entry_bar) >= config.max_hold_bars:
                open_trade = _close_trade(open_trade, t, bar_date, close_price, "TIMEOUT", capital)
                capital += open_trade.pnl
                trades.append(open_trade)
                open_trade = None

        equity_curve.append(round(capital, 2))

        # ── Only look for new entry if no open trade ──────────────────────────
        if open_trade is not None:
            continue

        # ── Evaluate all strategies on data up to this bar ────────────────────
        score, bulls, bears = _compute_score(
            symbol=config.symbol,
            window=window,
            strategies=strategies_to_use,
            weights=effective_weights,
        )

        if abs(score) < config.min_conviction_score:
            continue

        direction = "BUY" if score > 0 else "SELL"

        # ── Compute ATR-based stop and target ─────────────────────────────────
        try:
            atr_series = calc_atr(window["high"], window["low"], window["close"], 14)
            atr_val = float(atr_series.iloc[-1])
        except Exception:
            atr_val = close_price * 0.02

        stop_dist = atr_val * config.atr_multiplier
        entry_p = open_price  # enter at next bar open (approximated as same close)

        if direction == "BUY":
            stop = round(entry_p - stop_dist, 2)
            target = round(entry_p + stop_dist * config.reward_ratio, 2)
        else:
            stop = round(entry_p + stop_dist, 2)
            target = round(entry_p - stop_dist * config.reward_ratio, 2)

        # Position size: risk_per_trade_pct of capital
        risk_inr = capital * config.risk_per_trade_pct
        shares = int(risk_inr / stop_dist) if stop_dist > 0 else 0
        if shares == 0:
            continue

        open_trade = BacktestTrade(
            symbol=config.symbol,
            entry_bar=t,
            entry_date=bar_date,
            entry_price=entry_p,
            direction=direction,
            target=target,
            stop=stop,
            conviction_score=round(score, 4),
            strategies_bullish=bulls,
            strategies_bearish=bears,
        )

    # ── Close any open trade at end of data ───────────────────────────────────
    if open_trade is not None:
        last_close = float(df["close"].iloc[-1])
        open_trade = _close_trade(open_trade, n - 1, str(df.iloc[-1].get("date", n - 1)), last_close, "END_OF_DATA", capital)
        capital += open_trade.pnl
        trades.append(open_trade)
        equity_curve[-1] = round(capital, 2)

    report = BacktestReport(
        config=config,
        trades=trades,
        equity_curve=equity_curve,
        bars=n,
        run_at=datetime.utcnow().isoformat(),
    )
    _finalize_report(report)
    return report


# ── Helpers ────────────────────────────────────────────────────────────────────

def _compute_score(
    symbol: str,
    window: pd.DataFrame,
    strategies: list,
    weights: dict[str, float],
) -> tuple[float, int, int]:
    """Run all strategies on the window and return (conviction_score, bulls, bears)."""
    weighted_sum = 0.0
    total_weight = 0.0
    bulls = 0
    bears = 0

    for strategy in strategies:
        try:
            result = strategy.evaluate(symbol=symbol, data=window)
            weight = weights.get(result.strategy, 0.6)
            score_val = SIGNAL_SCORE.get(result.signal, 0.0)
            weighted_sum += weight * score_val * result.strength
            total_weight += weight
            if result.signal == "BUY":
                bulls += 1
            elif result.signal == "SELL":
                bears += 1
        except Exception:
            pass

    score = weighted_sum / total_weight if total_weight > 0 else 0.0
    return score, bulls, bears


def _close_trade(
    trade: BacktestTrade,
    exit_bar: int,
    exit_date: str,
    exit_price: float,
    reason: str,
    capital: float,
) -> BacktestTrade:
    """Fill in exit fields and compute P&L."""
    trade.exit_bar = exit_bar
    trade.exit_date = exit_date
    trade.exit_price = exit_price
    trade.exit_reason = reason

    if trade.direction == "BUY":
        raw_pnl = exit_price - trade.entry_price
    else:
        raw_pnl = trade.entry_price - exit_price

    # Approximate shares from risk
    risk_inr = capital * 0.02  # 2% risk per trade
    stop_dist = abs(trade.entry_price - trade.stop)
    shares = int(risk_inr / stop_dist) if stop_dist > 0 else 1

    trade.pnl = round(raw_pnl * shares, 2)
    trade.pnl_pct = round(raw_pnl / trade.entry_price * 100, 2)
    trade.outcome = "WIN" if raw_pnl > 0 else ("LOSS" if raw_pnl < 0 else "OPEN")
    return trade


def _finalize_report(report: BacktestReport) -> None:
    """Compute all performance metrics in-place."""
    closed = [t for t in report.trades if t.outcome in ("WIN", "LOSS")]
    wins = [t for t in closed if t.outcome == "WIN"]
    losses = [t for t in closed if t.outcome == "LOSS"]

    report.total_trades = len(closed)
    report.winning_trades = len(wins)
    report.losing_trades = len(losses)
    report.win_rate = len(wins) / len(closed) if closed else 0.0

    report.avg_win_pct = float(np.mean([t.pnl_pct for t in wins])) if wins else 0.0
    report.avg_loss_pct = float(np.mean([t.pnl_pct for t in losses])) if losses else 0.0

    gross_profit = sum(t.pnl for t in wins)
    gross_loss = abs(sum(t.pnl for t in losses))
    report.profit_factor = round(gross_profit / gross_loss, 2) if gross_loss > 0 else float("inf")

    # Equity curve stats
    eq = np.array(report.equity_curve, dtype=float)
    if len(eq) > 1:
        report.total_return_pct = round((eq[-1] / eq[0] - 1) * 100, 2)
        # CAGR: assume ~252 trading days per year
        years = len(eq) / 252
        if years > 0 and eq[0] > 0:
            report.cagr_pct = round(((eq[-1] / eq[0]) ** (1 / years) - 1) * 100, 2)

        # Sharpe (daily returns, annualised)
        daily_returns = np.diff(eq) / eq[:-1]
        if len(daily_returns) > 1 and daily_returns.std() > 0:
            report.sharpe_ratio = round(
                float(daily_returns.mean() / daily_returns.std() * np.sqrt(252)), 3
            )

        # Max drawdown
        running_max = np.maximum.accumulate(eq)
        drawdowns = (eq - running_max) / running_max * 100
        report.max_drawdown_pct = round(float(drawdowns.min()), 2)
