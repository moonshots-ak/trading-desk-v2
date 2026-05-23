from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# ─── Shared ──────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    timestamp: datetime


# ─── Strategy ─────────────────────────────────────────────────────────────────

Signal = Literal["BUY", "SELL", "HOLD", "NEUTRAL"]
Timeframe = Literal["intraday", "swing", "positional", "long_term"]
Conviction = Literal["HIGH", "MEDIUM", "LOW"]


class SignalResult(BaseModel):
    symbol: str
    strategy: str
    signal: Signal
    strength: float = Field(ge=0.0, le=1.0)
    timeframe: Timeframe
    rationale: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    @classmethod
    def neutral(
        cls,
        symbol: str,
        strategy: str,
        timeframe: Timeframe = "swing",
        rationale: str = "Insufficient data or strategy not yet triggered.",
    ) -> "SignalResult":
        return cls(
            symbol=symbol,
            strategy=strategy,
            signal="NEUTRAL",
            strength=0.0,
            timeframe=timeframe,
            rationale=rationale,
        )


class StrategyRequest(BaseModel):
    symbol: str = Field(examples=["RELIANCE.NS"])
    interval: str = "1d"
    period: str = "1y"


class AllStrategiesResponse(BaseModel):
    symbol: str
    signals: list[SignalResult]
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Technical ────────────────────────────────────────────────────────────────

class TechnicalRequest(BaseModel):
    symbol: str = Field(examples=["RELIANCE.NS"])
    interval: str = "1d"
    period: str = "6mo"


class TechnicalResponse(BaseModel):
    symbol: str
    interval: str
    indicators: dict[str, Any]
    summary: str
    signal: Signal
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Fundamental ──────────────────────────────────────────────────────────────

class FundamentalRequest(BaseModel):
    symbol: str = Field(examples=["RELIANCE.NS"])


class FundamentalResponse(BaseModel):
    symbol: str
    data: dict[str, Any]
    llm_summary: str
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Sector ───────────────────────────────────────────────────────────────────

class SectorRequest(BaseModel):
    sector: str = Field(examples=["Banking", "IT", "Pharma", "Auto"])


class SectorResponse(BaseModel):
    sector: str
    phase: str          # Expansion | Peak | Contraction | Recovery
    momentum: str       # Bullish | Bearish | Neutral
    top_picks: list[str]
    avoid: list[str]
    llm_summary: str
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Collation (Final Report) ─────────────────────────────────────────────────

class CollationRequest(BaseModel):
    symbol: str = Field(examples=["RELIANCE.NS"])
    timeframes: list[Timeframe] = ["swing", "positional"]
    include_fundamental: bool = True
    include_sector: bool = True


class PositionSizing(BaseModel):
    """Recommended position size for the trade."""
    method: str = "fixed_fractional"
    shares: int = 0
    capital_required: float = 0.0
    risk_amount: float = 0.0
    risk_pct_of_capital: float = 0.0
    risk_reward: float = 0.0
    trailing_stop: float | None = None
    warnings: list[str] = Field(default_factory=list)


class CollationResponse(BaseModel):
    symbol: str
    final_signal: Signal
    conviction: Conviction
    conviction_score: float = 0.0
    target_price: float | None = None
    stop_loss: float | None = None
    trailing_stop: float | None = None
    position_sizing: PositionSizing | None = None
    mtf_score: int | None = None          # multi-timeframe confluence score (0–6)
    fii_signal: str | None = None         # FII/DII flow signal: BULLISH/BEARISH/NEUTRAL
    investment_thesis: list[str]
    risk_factors: list[str]
    strategy_matrix: list[SignalResult]
    technical_summary: str
    fundamental_summary: str
    sector_summary: str
    report_markdown: str
    evaluated_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Workflow ──────────────────────────────────────────────────────────────────

class WatchlistItem(BaseModel):
    symbol: str
    name: str = ""
    sector: str = ""
    added_at: str = ""


class WatchlistResponse(BaseModel):
    symbols: list[WatchlistItem]


class WorkflowRunRequest(BaseModel):
    symbols: list[str] | None = None  # None = run the full watchlist


class WorkflowSymbolResult(BaseModel):
    symbol: str
    final_signal: Signal
    conviction: Conviction
    conviction_score: float
    entry_price: float | None = None
    target_price: float | None = None
    stop_loss: float | None = None
    strategies_bullish: int
    strategies_bearish: int
    report_path: str | None = None
    error: str | None = None


class WorkflowRunResult(BaseModel):
    run_id: str
    symbols_analyzed: int
    results: list[WorkflowSymbolResult]
    duration_s: float
    run_at: datetime = Field(default_factory=datetime.utcnow)


class TradeLogEntry(BaseModel):
    id: int
    run_id: str
    symbol: str
    signal_date: datetime
    signal: Signal
    conviction: Conviction
    conviction_score: float
    entry_price: float
    target_price: float | None = None
    stop_loss: float | None = None
    strategies_bullish: int
    strategies_bearish: int
    outcome: str  # OPEN | WIN | LOSS | SKIPPED
    outcome_price: float | None = None
    outcome_date: datetime | None = None
    report_path: str | None = None


class TradeLogResponse(BaseModel):
    entries: list[TradeLogEntry]
    total: int
